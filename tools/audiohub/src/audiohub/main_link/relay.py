"""`MainRelay`: sends a spoken request to main through the sessions daemon and streams the reply.

It implements the voice loop's `VoiceBrain` protocol (loop/conversation/turns.py).
Each `ask()` opens its own event subscription before sending, so nothing main
writes can be missed, then keeps the `turn_id` that `send` returns and reads
only that turn's events from main. Text from any other turn (another
channel's prompt, or a turn main started by itself) is never read out as this
reply; main reaches the user outside a turn through the hub's `notify`.
The reply comes back one sentence at a time (sentences.py).

A turn ends on main's `state` event for it: `idle` is a reply, `error` or
`stopped` a failed turn, and a `dropped` event naming it means it never left
main's queue. A turn that shows no event from main for TURN_STALL_TIMEOUT_S
(other agents' events don't count) is given up on, so a lost turn can't wedge the voice loop.
"""

import asyncio
import logging
import time
from collections.abc import AsyncGenerator, AsyncIterator
from typing import Any

from audiohub.main_link.client import DaemonClient, DaemonError
from audiohub.main_link.events import ReplyText, TurnDone
from audiohub.main_link.sentences import ReplySentences

logger = logging.getLogger(__name__)

SUBSCRIBER_KIND = "voice"
# How long a turn may show no event from main before it is given up on.
TURN_STALL_TIMEOUT_S = 300.0
IDLE_STATE = "idle"
FAILED_STATES = frozenset({"error", "stopped"})


class TurnStalledError(DaemonError):
    """A turn showed no activity for the stall timeout and was given up on."""


class MainRelay:
    """Voice's link to main: ask, interrupt and clear, all through the sessions daemon."""

    def __init__(
        self, client: DaemonClient | None = None, stall_timeout_s: float = TURN_STALL_TIMEOUT_S
    ) -> None:
        """Wire the relay; it connects per request, so nothing happens until `ask()`.

        Args:
            client: The daemon client; tests pass one aimed at a fake daemon.
            stall_timeout_s: How long a turn may show no events from main before it fails.
        """
        self._client = client or DaemonClient()
        self._stall_timeout_s = stall_timeout_s
        self._main_id: str | None = None
        # Set while an ask() waits on its turn: whether its first event has
        # arrived (so it is main's running turn), and whether a stop is pending.
        self._is_turn_open = False
        self._is_turn_running = False
        self._is_stop_wanted = False

    async def start(self) -> None:
        """Nothing to start: each request opens its own connection."""

    async def close(self) -> None:
        """Nothing to close: each request closes its own connection."""

    async def ask(self, text: str) -> AsyncGenerator[ReplyText | TurnDone, None]:
        """Send `text` to main and yield its reply a sentence at a time, then TurnDone.

        Raises:
            DaemonError: The daemon is down or refused, the stream broke, or the
                turn stalled (TurnStalledError).
        """
        started = time.monotonic()
        # Flags first: an interrupt() that lands while we subscribe must see the open turn.
        self._is_turn_open, self._is_turn_running, self._is_stop_wanted = True, False, False
        stream = None
        try:
            stream = await self._client.subscribe(SUBSCRIBER_KIND)
            main_id = await self._ensure_main()
            sent = await self._client.call("send", {"id": main_id, "prompt": text})
            turn_id = _turn_id_of(sent)
            events = _with_stall_timeout(aiter(stream), self._stall_timeout_s, main_id)
            is_error = True
            async for item in self._read_turn(events, main_id, turn_id):
                if isinstance(item, ReplyText):
                    yield item
                else:
                    is_error = item
            yield TurnDone(time.monotonic() - started, None, is_error)
        finally:
            self._is_turn_open = self._is_turn_running = False
            if stream is not None:
                stream.close()

    async def interrupt(self) -> None:
        """Stop this relay's running turn; a turn still queued is stopped once it starts.

        Main's other turns (another channel's prompt) are never stopped.

        Raises:
            DaemonError: The daemon refused or couldn't be reached.
        """
        if not self._is_turn_open:
            return
        self._is_stop_wanted = True
        if self._is_turn_running:
            await self._stop_main()

    async def clear(self) -> None:
        """Clear main's conversation (the daemon writes a handoff first and keeps main's id).

        Raises:
            DaemonError: The daemon refused or couldn't be reached.
        """
        await self._client.call("clear", {"id": await self._ensure_main()})

    async def _ensure_main(self) -> str:
        """Main's id, starting main first when it isn't running."""
        status = await self._client.call("ensure_main")
        if not isinstance(status, dict) or not isinstance(status.get("id"), str):
            raise DaemonError("the sessions daemon sent no id for main")
        self._main_id = status["id"]
        return self._main_id

    async def _stop_main(self) -> None:
        self._is_stop_wanted = False
        await self._client.call("interrupt", {"id": self._main_id})

    async def _read_turn(
        self, events: AsyncIterator[dict[str, Any]], main_id: str, turn_id: str
    ) -> AsyncIterator[ReplyText | bool]:
        """Yield the turn's sentences, then whether it failed (a bool), ignoring other turns.

        Raises:
            DaemonError: The stream ended before the turn did.
        """
        sentences = ReplySentences()
        async for event in events:
            if event.get("agent") != main_id:
                continue
            if event.get("type") == "dropped" and turn_id in event.get("turn_ids", ()):
                yield True
                return
            if event.get("turn_id") != turn_id:
                continue
            await self._note_running()
            ended = _turn_end(event)
            texts = _sentences_of(event, sentences) if ended is None else sentences.flush()
            for sentence in texts:
                yield ReplyText(sentence)
            if ended is not None:
                yield ended
                return
        raise DaemonError("the sessions daemon ended the event stream mid-turn")

    async def _note_running(self) -> None:
        """The turn's first event: it is main's running turn now, so a pending stop goes out."""
        self._is_turn_running = True
        if not self._is_stop_wanted:
            return
        try:
            await self._stop_main()
        except DaemonError:
            # The user already said stop and its replies are muted; failing the
            # turn here would speak TURN_ERROR_TEXT right after "stop".
            logger.exception("couldn't send the pending stop to main")


def _turn_id_of(sent: Any) -> str:
    """The turn id `send` returned, or DaemonError."""
    turn_id = sent.get("turn_id") if isinstance(sent, dict) else None
    if not isinstance(turn_id, str):
        raise DaemonError("the sessions daemon sent no turn id")
    return turn_id


def _turn_end(event: dict[str, Any]) -> bool | None:
    """True or False (failed or not) for a state event that ends the turn, else None."""
    if event.get("type") != "state":
        return None
    state = event.get("state")
    if state == IDLE_STATE:
        return False
    return True if state in FAILED_STATES else None


def _sentences_of(event: dict[str, Any], sentences: ReplySentences) -> list[str]:
    """The sentences a text event completes ([] for any other event)."""
    kind, text = event.get("type"), event.get("text")
    key = (event.get("message_id"), event.get("part"))
    if not isinstance(text, str):
        return []
    if kind == "delta":
        return sentences.add_delta(key, text)
    if kind != "message":
        return []
    if event.get("interrupted"):
        # A reply cut off by a stop or a failure: its unfinished sentence isn't spoken.
        sentences.drop_open_part()
        return []
    return sentences.add_whole(key, text)


async def _with_stall_timeout(
    events: AsyncIterator[dict[str, Any]], timeout_s: float, main_id: str
) -> AsyncIterator[dict[str, Any]]:
    """Yield `events`, raising TurnStalledError when main sends none for `timeout_s`.

    Events from other agents are passed on but don't restart the clock, so a busy
    fleet can't keep a lost turn alive.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while True:
        try:
            event = await asyncio.wait_for(anext(events), max(deadline - loop.time(), 0.0))
        except StopAsyncIteration:
            return
        except TimeoutError as error:
            # The caller closes the connection, which ends the abandoned read.
            raise TurnStalledError(f"main showed no activity for {timeout_s:.0f} s") from error
        if event.get("agent") == main_id:
            deadline = loop.time() + timeout_s
        yield event

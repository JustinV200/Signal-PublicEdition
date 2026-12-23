"""`MainTurns`: feeds the user's requests to main and its replies to the kernel.

Requests go to main (through the relay, `audiohub.main_link.MainRelay`) one
at a time, because only one ask() may run at once. Utterances that arrive
while a turn runs are merged into one follow-up request, joined in order, so
main answers everything the user said instead of working through a backlog
turn by turn. The merged request is capped at
MAX_QUEUED_CHARS; when the oldest utterances must go to fit, the user is told
so out loud. A turn the relay can't finish (the daemon is down, or the turn
stalled) is a failed turn: the user hears TURN_ERROR_TEXT and the next request
runs as usual. Each ReplyText (one sentence) becomes a high-priority kernel
message from "claude", marked as a direct reply. "Claude, stop" empties the
queue, interrupts the running turn and silences the rest of that turn's replies.
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncGenerator
from typing import Protocol

from audiohub.main_link import DaemonError, ReplyText, TurnDone

from ..status import StatusLine, format_duration, quote
from .outbox import HUB_SOURCE, KernelSubmit, submit_direct_reply, submit_text
from .routing import ConversationState

logger = logging.getLogger(__name__)

TURN_ERROR_TEXT = "Sorry, I couldn't get an answer from main. Please try again."
# Longest merged follow-up request, in characters (a minute or two of speech).
# Whole utterances are dropped oldest first to fit, and the user hears
# DROPPED_SPEECH_TEXT, so nothing goes missing silently.
MAX_QUEUED_CHARS = 1500
DROPPED_SPEECH_TEXT = "Sorry, I lost some of what you said while I was busy. Please repeat it."


class VoiceBrain(Protocol):
    """What the conversation needs from `audiohub.main_link.MainRelay`."""

    async def start(self) -> None:
        """Get ready to take requests."""
        ...

    async def close(self) -> None:
        """Release whatever start() took."""
        ...

    def ask(self, text: str) -> AsyncGenerator[ReplyText | TurnDone, None]:
        """Stream the reply to one request, ending with TurnDone."""
        ...

    async def interrupt(self) -> None:
        """Stop the running turn early."""
        ...

    async def clear(self) -> None:
        """Start main on a fresh conversation ("new")."""
        ...


class MainTurns:
    """Runs main's turns one after another, merging requests that pile up meanwhile."""

    def __init__(
        self,
        relay: VoiceBrain,
        submit: KernelSubmit,
        state: ConversationState,
        status: StatusLine,
    ) -> None:
        """Create the worker; `run()` starts it.

        Args:
            relay: The started link to main.
            submit: Sends replies to the kernel.
            state: Told when turns start and finish.
            status: Shows thinking, queued and turn results.
        """
        self._relay = relay
        self._submit = submit
        self._state = state
        self._status = status
        self._waiting: list[str] = []
        self._has_waiting = asyncio.Event()
        self._is_turn_running = False
        self._is_turn_cancelled = False
        # Whether the user was already told that speech was dropped from the
        # requests now waiting, so the notice is spoken once per merged request.
        self._has_announced_drop = False

    def add(self, request: str) -> None:
        """Queue a request; everything queued during a turn becomes one request after it.

        If the merged request would pass MAX_QUEUED_CHARS, the oldest queued
        utterances are dropped (the newest is always kept) and the user is told,
        once per merged request.
        """
        if self._is_turn_running or self._waiting:
            self._status.show("queued", quote(request))
        self._waiting.append(request)
        is_any_dropped = False
        while len(self._waiting) > 1 and len(" ".join(self._waiting)) > MAX_QUEUED_CHARS:
            logger.warning("queued speech is too long; dropping %r", self._waiting.pop(0))
            is_any_dropped = True
        if is_any_dropped and not self._has_announced_drop:
            submit_text(self._submit, HUB_SOURCE, DROPPED_SPEECH_TEXT, "high")
            self._has_announced_drop = True
        self._has_waiting.set()

    async def run(self) -> None:
        """Handle queued requests forever (until cancelled)."""
        while True:
            await self._has_waiting.wait()
            request = " ".join(self._waiting)
            self._waiting.clear()
            self._has_waiting.clear()
            self._has_announced_drop = False
            await self._run_turn(request)

    async def cancel(self) -> None:
        """Drop queued requests, interrupt the running turn and mute its remaining replies."""
        self._waiting.clear()
        self._has_waiting.clear()
        # The dropped-speech notice belongs to the requests just discarded.
        self._has_announced_drop = False
        if not self._is_turn_running:
            return
        self._is_turn_cancelled = True
        try:
            await self._relay.interrupt()
        except DaemonError:
            # The turn's replies are muted either way; a failed stop (the daemon
            # restarting or refusing) mustn't end the hub, so it keeps listening.
            logger.exception("couldn't stop main's running turn")

    async def clear(self) -> None:
        """Handle "new": drop queued requests, stop the running turn, then clear main.

        Raises:
            Exception: Whatever the relay's clear() raises (the daemon is down or refused).
        """
        await self.cancel()
        await self._relay.clear()

    async def _run_turn(self, request: str) -> None:
        self._is_turn_running = True
        self._is_turn_cancelled = False
        self._state.turn_started()
        self._status.show("thinking", quote(request))
        try:
            await self._forward_replies(request)
        except Exception:
            # Broad on purpose: any daemon or relay failure ends this turn only.
            # The user hears that it failed and the hub keeps listening.
            logger.exception("main's turn failed for request %r", request)
            submit_text(self._submit, HUB_SOURCE, TURN_ERROR_TEXT, "high")
        finally:
            self._is_turn_running = False
            self._state.turn_finished()

    async def _forward_replies(self, request: str) -> None:
        # aclosing: if this task is cancelled mid-turn, the relay's generator
        # is closed here rather than whenever the garbage collector gets to it.
        async with contextlib.aclosing(self._relay.ask(request)) as events:
            async for event in events:
                if isinstance(event, TurnDone):
                    self._status.show("turn done", describe_turn(event))
                elif self._is_turn_cancelled:
                    logger.info("dropping reply from a cancelled turn: %r", event.text)
                else:
                    submit_direct_reply(self._submit, event.text)


def describe_turn(turn: TurnDone) -> str:
    """Summarise a finished turn for the status line, e.g. "main 6.6 s, $0.0123"."""
    parts = [f"main {format_duration(turn.duration_s)}"]
    if turn.cost_usd is not None:
        parts.append(f"${turn.cost_usd:.4f}")
    if turn.is_error:
        parts.append("ended early")
    return ", ".join(parts)

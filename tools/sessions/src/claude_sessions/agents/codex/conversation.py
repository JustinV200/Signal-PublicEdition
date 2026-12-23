"""Conversation: the running half of a Codex session. It runs a turn and takes what
app-server sends.

Only turn/completed for the thread and turn in use, or the process going away, ends a
turn. One TurnEnded comes per turn.
"""

import asyncio
import logging
from collections.abc import Coroutine, Mapping
from typing import Any

from claude_sessions.agents.acp.approvals import OpenAsks
from claude_sessions.agents.agent_process import close_process
from claude_sessions.agents.codex.requests import Asked, Requests
from claude_sessions.agents.codex.seams import CodexDeps
from claude_sessions.agents.codex.stopping import stop_commands
from claude_sessions.agents.codex.translate import events
from claude_sessions.agents.codex.turn import CodexTurn
from claude_sessions.agents.codex.words import (
    INTERRUPTED,
    NOT_STOPPED,
    TOO_SLOW,
)
from claude_sessions.agents.events import AgentEvent, TurnEnded
from claude_sessions.agents.jsonrpc import JsonRpcError, JsonRpcPeer, PeerClosed
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.models import codex_limits

logger = logging.getLogger(__name__)


class Conversation:
    """One app-server's conversation (see the module doc).

    Attributes:
        peer: The connection, set once the process is started.
        thread_id: The thread in use; everything about another is dropped.
        requests: Answers app-server's requests.
        turn: The open turn, or None.
        lost_reason: How the turn that was open when Codex went away ended, or None.
    """

    def __init__(
        self, deps: CodexDeps, agent_id: str, asks: OpenAsks, requests: Requests, signed_out: str
    ) -> None:
        self.peer: JsonRpcPeer | None = None
        self.thread_id = ""
        self.requests = requests
        self.asks = asks
        self.turn: CodexTurn | None = None
        self.task: asyncio.Task | None = None
        self.lost_reason: str | None = None
        self.is_closing = False  # close() kills every process itself.
        self.events: asyncio.Queue[AgentEvent | None] = asyncio.Queue()
        self._deps, self._agent_id, self._signed_out = deps, agent_id, signed_out
        self._asked: Asked | None = None
        self._completed: asyncio.Future[Mapping] | None = None
        self._is_stopped_early = False  # A Stop that came while Codex was starting.
        self._sending: set[asyncio.Task] = set()

    def begin(self, turn: CodexTurn, running: Coroutine[Any, Any, TurnEnded]) -> None:
        """Open a turn; `running` does its work and returns how it ended."""
        turn.is_interrupted, self._is_stopped_early = self._is_stopped_early, False
        self.turn = turn
        self._asked = Asked(turn)
        self._completed = asyncio.get_running_loop().create_future()
        self.task = asyncio.create_task(self._run(turn, running))

    async def run(self, turn: CodexTurn, method: str, params: Mapping) -> TurnEnded:
        """Send the request that starts the turn and wait for its end."""
        # No await from this check to the write, so an interrupt can't slip between.
        if turn.is_interrupted:
            return turn.ended(INTERRUPTED)
        completed = self._completed
        turn.is_sent = True
        try:
            reply = await self.peer.call(method, params, self._deps.control_timeout_s)
        except PeerClosed as error:
            return self._lost(turn, error)
        except JsonRpcError as error:
            return turn.ended(INTERRUPTED if turn.is_interrupted else str(error))
        except TimeoutError:
            await self._close()  # The turn may be running all the same.
            return turn.ended(TOO_SLOW)
        started = reply.get("turn") if isinstance(reply, Mapping) else None
        turn.on_reply(started.get("id") if isinstance(started, Mapping) else None)
        closed = asyncio.create_task(self.peer.wait_closed())
        try:
            await asyncio.wait({completed, closed}, return_when=asyncio.FIRST_COMPLETED)
            if not completed.done():
                return self._lost(turn, closed.result())
        finally:
            closed.cancel()
        return turn.on_completed(completed.result(), codex_limits.reset_words(), self._signed_out)

    async def interrupt(self) -> None:
        """Stop the open turn and withdraw its cards.

        Before the first turn (Codex is still starting) the stop is kept for that turn,
        which then ends as interrupted without being sent. Between turns it does nothing.
        """
        turn = self.turn
        if turn is None:
            self._is_stopped_early = self.task is None
            return
        is_first = not turn.is_interrupted
        send_now = turn.stop()
        self.asks.cancel()
        if is_first:
            self._spawn(self._close_unless_ended(turn, self.task))
        if send_now:
            self._spawn(self._send_interrupt(turn))

    def on_request(self, method: str, params: Mapping, request_id: int | str) -> Coroutine:
        """A request from app-server; the checks run now (see JsonRpcPeer)."""
        is_open = self._completed is not None and not self._completed.done()
        return self.requests.answer(method, params, request_id, self._asked if is_open else None)

    def on_notification(self, method: str, params: Mapping) -> None:
        """A notification of the thread in use; everything else is dropped."""
        thread_id = params.get("threadId")
        if thread_id is not None and thread_id != self.thread_id:
            return
        turn = self.turn
        if method in ("turn/started", "turn/completed"):
            self._turn_notice(method, params.get("turn"))
            return
        is_of_turn = turn is not None and params.get("turnId") == turn.turn_id
        if is_of_turn:
            self._keep_changes(method, params)
        for event in events(method, params, turn if is_of_turn else None):
            self.events.put_nowait(event)

    def _turn_notice(self, method: str, notice: object) -> None:
        turn = self.turn
        if turn is None or not isinstance(notice, Mapping):
            return
        if method == "turn/started":
            if turn.on_started(notice.get("id")):
                self._spawn(self._send_interrupt(turn))
        elif notice.get("id") == turn.turn_id and not self._completed.done():
            self.asks.cancel()
            self._completed.set_result(notice)

    def _keep_changes(self, method: str, params: Mapping) -> None:
        """Remember which files each patch touches: its approval request doesn't say."""
        if method == "item/fileChange/patchUpdated":
            self._asked.items[str(params.get("itemId"))] = {"changes": params.get("changes")}
        item = params.get("item")
        is_started = method == "item/started" and isinstance(item, Mapping)
        if is_started and item.get("type") == "fileChange" and isinstance(item.get("id"), str):
            self._asked.items[item["id"]] = item

    async def _run(self, turn: CodexTurn, running: Coroutine[Any, Any, TurnEnded]) -> None:
        try:
            ended = await running
        except Exception as error:
            logger.exception("A turn with Codex failed")
            ended = turn.ended(f"{type(error).__name__}: {error}")
        self.asks.cancel()
        is_stopped = turn.is_interrupted and turn.is_sent and not self.is_closing
        if is_stopped and not self.peer.is_closed:
            try:
                ended = await self._stop_commands(turn) or ended
            except Exception as error:
                logger.exception("Ending a stopped turn's commands failed")
                await self._close()  # They may still run; closing ends them.
                ended = turn.ended(f"{type(error).__name__}: {error}")
                self.lost_reason = ended.error_detail
        self.turn = self._asked = None
        self.events.put_nowait(ended)

    async def stop_commands(self) -> str | None:
        """End the thread's commands; else Codex is closed, and this says so."""
        args = (self.peer, self.thread_id, self._agent_id, self._deps.control_timeout_s)
        failed = await stop_commands(*args)
        if failed is not None:
            self.lost_reason = failed
        return failed

    async def _stop_commands(self, turn: CodexTurn) -> TurnEnded | None:
        failed = await self.stop_commands()
        return None if failed is None else turn.ended(failed)

    async def _send_interrupt(self, turn: CodexTurn) -> None:
        """Ask Codex to stop. Its refusal ("no active turn") means the end is on its way."""
        params = {"threadId": turn.thread_id, "turnId": turn.turn_id}
        try:
            await self.peer.call("turn/interrupt", params, self._deps.control_timeout_s)
        except (PeerClosed, JsonRpcError, TimeoutError) as error:
            logger.info("Interrupting agent %s: %s", self._agent_id, error)

    async def _close_unless_ended(self, turn: CodexTurn, task: asyncio.Task) -> None:
        """Close a Codex whose turn hasn't ended stop_grace_s after the Stop."""
        await asyncio.wait({task}, timeout=self._deps.stop_grace_s)
        if task.done() or self.peer is None or self.peer.is_closed:
            return
        logger.warning("Agent %s ignored a stop; closing it", self._agent_id)
        turn.failure = NOT_STOPPED
        await self._close()

    async def _close(self) -> None:
        try:
            await close_process(self.peer, self._agent_id)
        except SessionError:
            logger.exception("Couldn't close agent %s completely", self._agent_id)

    def _lost(self, turn: CodexTurn, reason: object) -> TurnEnded:
        ended = turn.ended(turn.failure or (INTERRUPTED if turn.is_interrupted else str(reason)))
        self.lost_reason = ended.error_detail
        return ended

    def _spawn(self, work: Coroutine) -> None:
        task = asyncio.create_task(work)
        self._sending.add(task)
        task.add_done_callback(self._sending.discard)

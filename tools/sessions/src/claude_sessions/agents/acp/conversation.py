"""Conversation: the running half of an ACP session. It sends a turn's prompts and takes
everything the agent sends back.

A turn is open from the Signal prompt to its TurnEnded; a prompt is out from the request to
its reply. Text, tool calls, approval cards and questions only count while a prompt is out,
for the session in use. One TurnEnded comes per turn, whatever happens to the agent.
"""

import asyncio
import contextlib
import logging
from collections.abc import Coroutine, Mapping
from typing import Any

from claude_sessions.agents.acp.approvals import Approvals, OpenAsks
from claude_sessions.agents.acp.profile import AcpProfile, Answerer
from claude_sessions.agents.acp.questions import answer_form
from claude_sessions.agents.acp.translate import Translator, context_usage
from claude_sessions.agents.acp.turn import Turn
from claude_sessions.agents.acp.watch import Watch
from claude_sessions.agents.adapter import QuestionAsker
from claude_sessions.agents.agent_process import close_process
from claude_sessions.agents.events import AgentEvent, AssistantText, Compacted, TurnEnded
from claude_sessions.agents.jsonrpc import (
    METHOD_NOT_FOUND,
    JsonRpcError,
    JsonRpcPeer,
    PeerClosed,
)
from claude_sessions.daemon.session.errors import SessionError

logger = logging.getLogger(__name__)

PERMISSION = "session/request_permission"
ELICITATION = "elicitation/create"
# How long a cancelled turn may take to end before the agent is closed.
CANCEL_GRACE_S = 30.0


class Conversation:
    """One agent process's conversation (see the module doc).

    Attributes:
        peer: The connection, set once the process is started.
        session_id: The ACP session in use; updates for any other are dropped.
        answerer: The gate permission requests go to.
        turn: The open Signal turn, or None.
        lost_reason: How the turn that was open when the agent went away ended, or None.
    """

    def __init__(
        self,
        profile: AcpProfile,
        agent_id: str,
        answerer: Answerer,
        ask: QuestionAsker,
        is_private: bool = False,
    ) -> None:
        self._is_private = is_private
        self.peer: JsonRpcPeer | None = None
        self.session_id = ""
        self.answerer = answerer
        self.turn: Turn | None = None
        self.task: asyncio.Task | None = None
        self.lost_reason: str | None = None
        self._agent_id = agent_id
        self._grace: asyncio.Task | None = None
        self.events: asyncio.Queue[AgentEvent | None] = asyncio.Queue()
        self.asks = OpenAsks()
        self._approvals = Approvals(self.asks)
        self.asks.is_private = is_private
        self._ask = ask
        self._profile = profile
        self._translator = Translator()
        self.watch = Watch(profile, agent_id, self._cancel_prompt)
        self._is_prompting = False
        self._is_stopped_early = False  # A Stop that came while the agent was starting.
        self._cancelling: set[asyncio.Task] = set()

    def begin(self, turn: Turn, running: Coroutine[Any, Any, TurnEnded]) -> None:
        """Open a turn; `running` does its work and returns how it ended."""
        turn.is_interrupted, self._is_stopped_early = self._is_stopped_early, False
        self.turn = turn
        self.task = asyncio.create_task(self._run(turn, running))

    async def prompts(self, turn: Turn, text: str) -> TurnEnded:
        """Send the turn's prompt, and more while Turn asks for them; returns its end."""
        while True:
            # No await from this check to the write, so an interrupt can't slip between.
            if turn.is_interrupted:
                return turn.interrupted()
            reply = await self._prompt(text)
            self._emit(self._translator.flush(), turn)
            await self.asks.withdraw()
            await self.watch.settle()
            step = turn.on_reply(reply)
            if step.ended is not None:
                if isinstance(reply, PeerClosed):
                    self.lost_reason = step.ended.error_detail
                return step.ended
            text = step.prompt

    async def interrupt(self) -> None:
        """Stop the open turn: withdraw its cards and tell the agent.

        Before the first turn (the agent is still starting) the stop is kept for that turn,
        which then ends as interrupted without sending its prompt. Between turns it does nothing.
        """
        if self.turn is None:
            self._is_stopped_early = self.task is None
            return
        self.turn.is_interrupted = True
        await self._cancel()

    def on_request(self, method: str, params: Mapping, request_id: int | str) -> Coroutine:
        """A request from the agent; the checks run now (see JsonRpcPeer).

        Raises:
            JsonRpcError: Signal offers no such method.
        """
        turn = self.turn if self._is_prompting else None
        if method == PERMISSION:
            return self._approvals.request(request_id, params, turn, self.answerer)
        if method == ELICITATION:
            return answer_form(params, turn, self.asks, self._ask)
        raise JsonRpcError(f"Signal has no method {method}.", METHOD_NOT_FOUND)

    def on_notification(self, method: str, params: Mapping) -> None:
        """A session/update of the session in use; everything else is dropped."""
        update = params.get("update")
        if method != "session/update" or params.get("sessionId") != self.session_id:
            return
        if not isinstance(update, Mapping):
            return
        self.answerer.see(update)
        turn = self.turn if self._is_prompting else None
        self.watch.see(update, turn)
        if usage := context_usage(update):
            self.events.put_nowait(usage)
        if turn is None:
            return
        if status := self._profile.compaction(update):
            turn.note_compaction(status)
            if status == "completed":
                self.events.put_nowait(Compacted("manual" if turn.is_compaction else "auto"))
        self._emit(self._translator.events(update), turn)

    async def _run(self, turn: Turn, running: Coroutine[Any, Any, TurnEnded]) -> None:
        try:
            ended = await running
        except Exception as error:
            detail = not self._is_private  # A private agent's error may quote its text.
            logger.error("A turn with the local agent failed", exc_info=detail)
            turn.fail(f"{type(error).__name__}: {error}")
            ended = turn.on_reply({"error": {}}).ended
        self.turn = None
        self.events.put_nowait(ended)

    async def _prompt(self, text: str) -> Mapping | PeerClosed:
        """One session/prompt and its reply, in the shape Turn reads."""
        params = {"sessionId": self.session_id, "prompt": [{"type": "text", "text": text}]}
        self.watch.new_prompt()
        self._translator.new_prompt()
        self._is_prompting = True
        try:
            reply = await self.peer.call("session/prompt", params)
        except PeerClosed as error:
            return error
        except JsonRpcError as error:
            return {"error": {"message": self._profile.error_words(error.data) or str(error)}}
        finally:
            self._is_prompting = False
        return reply if isinstance(reply, Mapping) else {}

    async def _cancel(self) -> None:
        """Withdraw the cards and ask the agent to stop, then hold it to that."""
        self.asks.cancel()
        if self._grace is None or self._grace.done():
            self._grace = asyncio.create_task(self._close_unless_ended(self.turn, self.task))
        with contextlib.suppress(PeerClosed):  # The prompt's call fails with it instead.
            await self.peer.notify("session/cancel", {"sessionId": self.session_id})

    async def _close_unless_ended(self, turn: Turn, task: asyncio.Task) -> None:
        """Close an agent whose turn hasn't ended CANCEL_GRACE_S after the cancel."""
        await asyncio.wait({task}, timeout=CANCEL_GRACE_S)
        if task.done() or self.peer.is_closed:
            return
        logger.warning("Agent %s ignored a cancel; closing it", self._agent_id)
        turn.closed_unstopped()
        try:
            await close_process(self.peer, self._agent_id)
        except SessionError:
            logger.exception("Couldn't close agent %s completely", self._agent_id)

    def _cancel_prompt(self, turn: Turn) -> None:
        """Signal gives up on the prompt that is out (not an interrupt by the owner)."""
        if turn is self.turn:
            task = asyncio.create_task(self._cancel())
            self._cancelling.add(task)
            task.add_done_callback(self._cancelling.discard)

    def _emit(self, events: list[AgentEvent], turn: Turn) -> None:
        for event in events:
            if isinstance(event, AssistantText):
                turn.note_text(event.text)
            self.events.put_nowait(event)

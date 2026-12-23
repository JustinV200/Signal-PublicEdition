"""AcpSession: an AgentSession on any ACP agent (the process and commands; conversation.py: turns).

No prompt text starting with "/" reaches the agent: slash commands can run shell lines unasked.
"""

import asyncio
import dataclasses
import logging
import re
from collections.abc import AsyncIterator

from claude_sessions.agents.acp.connect import (
    CONTROL_TIMEOUT_S,
    Connection,
    clear_conversation,
    open_conversation,
)
from claude_sessions.agents.acp.conversation import Conversation
from claude_sessions.agents.acp.profile import AcpProfile
from claude_sessions.agents.acp.turn import Turn
from claude_sessions.agents.adapter import CallLogger, LaunchSpec, QuestionAsker, ToolCallDecider
from claude_sessions.agents.agent_process import close_process, marker_env
from claude_sessions.agents.commands import CommandInfo, session_commands
from claude_sessions.agents.events import AgentEvent, AssistantText
from claude_sessions.agents.jsonrpc import JsonRpcPeer
from claude_sessions.approvals import validate_permission_mode
from claude_sessions.daemon.session.errors import SessionError

logger = logging.getLogger(__name__)

SESSION_COMMANDS = frozenset({"clear", "compact", "context", "model", "stop", "help"})
COMPACT_COMMAND = "/compact"
# What OpenCode reads as a command: its JavaScript trim() also drops U+FEFF, which strip() keeps.
COMMAND_START = re.compile(r"[\s\ufeff]*/")
CLOSED_WHILE_STARTING = "The agent was closed while it started."


class AcpSession:
    """One agent process and its conversation."""

    def __init__(
        self,
        profile: AcpProfile,
        spec: LaunchSpec,
        decide: ToolCallDecider,
        ask: QuestionAsker,
        log_call: CallLogger | None,
        control_timeout_s: float = CONTROL_TIMEOUT_S,
    ) -> None:
        """Hold what to launch; nothing runs until start()."""
        self._profile = profile
        self._spec = spec
        self._gate = (decide, log_call)
        self._agent_id = spec.agent_id or f"acp-{spec.session_id or spec.resume}"
        answerer = profile.answerer(spec, decide, log_call)
        is_private = spec.private is not None
        self._chat = Conversation(profile, self._agent_id, answerer, ask, is_private)
        self._timeout_s = control_timeout_s
        self._link: Connection | None = None
        self._model: str | None = None  # Only a live switch: a new conversation needs it again.
        self._watching: asyncio.Task | None = None
        self._gone_reason = ""
        self._closing: asyncio.Task | None = None

    async def start(self) -> None:
        """Start the agent and open (or resume) the conversation.

        Raises:
            SessionError: The agent didn't start, or refused the saved conversation.
        """
        launched = await self._profile.prepare(self._spec)
        self._refuse_if_closing()
        chat = self._chat
        chat.peer = JsonRpcPeer(
            launched.argv,
            self._spec.cwd,
            {**launched.env, **marker_env(self._agent_id)},
            chat.on_request,
            chat.on_notification,
            is_private=self._spec.private is not None,
        )
        try:
            await chat.peer.start()
        except OSError as error:
            raise SessionError(f"The local agent couldn't be started: {error}") from error
        if self._closing is not None:  # A close overtook the spawn and may have missed it.
            await close_process(chat.peer, self._agent_id)
        self._refuse_if_closing()
        self._watching = asyncio.create_task(self._watch_exit(chat.peer))
        self._link = Connection(chat.peer, self._spec.cwd, launched.mcp_servers, self._timeout_s)
        await self._link.initialize()
        await open_conversation(self._chat, self._link, self._profile, self._spec.resume)
        if launched.notice:
            chat.events.put_nowait(AssistantText(launched.notice))

    async def send(self, prompt: str) -> None:
        """Start a turn with one user message.

        Raises:
            SessionError: The agent isn't running, or a turn is.
        """
        if COMMAND_START.match(prompt):
            prompt = f"Message: {prompt.lstrip()}"
        turn = self._new_turn()
        self._chat.begin(turn, self._chat.prompts(turn, prompt))

    async def compact(self) -> None:
        """Compact in a turn of its own, which only ends well if the agent says it worked."""
        turn = self._new_turn(is_compaction=True)
        self._chat.begin(turn, self._chat.prompts(turn, COMPACT_COMMAND))

    async def clear(self) -> None:
        """Open a new conversation in the same process, in a turn of its own."""
        turn = self._new_turn()
        value = None if self._model is None else self._profile.model_value(self._model)
        self._chat.begin(turn, clear_conversation(self._chat, self._link, turn, value))

    async def events(self) -> AsyncIterator[AgentEvent]:
        """Every event until the agent process is gone.

        Raises:
            SessionError: It went away without being closed; the message says why, so the
                owner sees that rather than the daemon's general words.
        """
        while (event := await self._chat.events.get()) is not None:
            yield event
        if self._closing is None and self._gone_reason:
            raise SessionError(self._gone_reason)

    async def interrupt(self) -> None:
        """Stop the open turn, if any."""
        await self._chat.interrupt()

    async def set_permission_mode(self, mode: str) -> None:
        """Gate later requests by the new mode.

        Raises:
            PermissionModeError: The mode isn't allowed.
        """
        self._spec = dataclasses.replace(self._spec, permission_mode=validate_permission_mode(mode))
        self._chat.answerer = self._profile.answerer(self._spec, *self._gate)

    async def set_model(self, model: str) -> None:
        """Switch the live conversation's model.

        Raises:
            SessionError: The agent refused it; it keeps its model.
        """
        link = self._running_link()
        await link.set_model(self._chat.session_id, self._profile.model_value(model))
        self._model = model
        self._spec = dataclasses.replace(self._spec, model=model)  # The gate checks this one.
        self._chat.answerer = self._profile.answerer(self._spec, *self._gate)

    async def commands(self) -> list[CommandInfo]:
        """Signal's session commands; an ACP agent's own are never run."""
        return session_commands(self._profile.name, SESSION_COMMANDS)

    async def close(self) -> None:
        """Stop the agent and everything it started. Safe to call more than once.

        Raises:
            SessionError: Some of its processes are still alive.
        """
        last = self._closing
        if last is None or (last.done() and last.exception()):  # A failed close tries again.
            self._closing = asyncio.create_task(self._close())
        await asyncio.shield(self._closing)

    async def _close(self) -> None:
        chat = self._chat
        if chat.turn is not None:
            chat.turn.is_interrupted = True  # So nothing more is sent.
        await chat.asks.withdraw()
        try:
            if chat.peer is not None:
                await close_process(chat.peer, self._agent_id)
        finally:
            if chat.task is not None:
                await asyncio.wait({chat.task})
            chat.events.put_nowait(None)

    async def _watch_exit(self, peer: JsonRpcPeer) -> None:
        """End events() once the process is gone, after the open turn's end."""
        reason = await peer.wait_closed()
        said = "(private)" if self._spec.private is not None else reason
        logger.info("Agent %s is gone: %s", self._agent_id, said)
        if self._chat.task is not None:
            await asyncio.wait({self._chat.task})
        self._gone_reason = self._chat.lost_reason or str(reason)
        self._chat.events.put_nowait(None)

    def _new_turn(self, is_compaction: bool = False) -> Turn:
        self._running_link()
        if self._chat.turn is not None:
            raise SessionError("A turn is already running.")
        return Turn(self._chat.session_id, is_compaction)

    def _running_link(self) -> Connection:
        """The connection, or SessionError when the agent isn't running."""
        # Ask the peer, not the watcher: a turn begun after it closed would end after events() did.
        is_gone = self._link is None or self._closing is not None or self._link.peer.is_closed
        if is_gone or not self._chat.session_id:
            raise SessionError("The local agent isn't running.")
        return self._link

    def _refuse_if_closing(self) -> None:
        if self._closing is not None:
            raise SessionError(CLOSED_WHILE_STARTING)

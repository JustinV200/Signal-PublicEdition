"""CodexSession: an AgentSession on `codex app-server` (the process and commands;
conversation.py: turns).
"""

import asyncio
import dataclasses
from collections.abc import AsyncIterator
from pathlib import Path

from claude_sessions.agents.acp.approvals import OpenAsks
from claude_sessions.agents.adapter import CallLogger, LaunchSpec, QuestionAsker, ToolCallDecider
from claude_sessions.agents.agent_process import close_process
from claude_sessions.agents.codex.connect import Connection
from claude_sessions.agents.codex.conversation import Conversation
from claude_sessions.agents.codex.own_turns import (
    clearing,
    compaction,
    shut_down,
    wait_gone,
)
from claude_sessions.agents.codex.requests import Requests
from claude_sessions.agents.codex.seams import CodexDeps
from claude_sessions.agents.codex.threads import Threads
from claude_sessions.agents.codex.turn import CodexTurn
from claude_sessions.agents.codex.words import (
    NOT_RUNNING,
    signed_out_words,
    unknown_model_words,
)
from claude_sessions.agents.commands import CommandInfo, session_commands
from claude_sessions.agents.events import AgentEvent
from claude_sessions.agents.jsonrpc import JsonRpcPeer
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.roles import limits_outside_claude

SESSION_COMMANDS = frozenset({"clear", "compact", "context", "model", "stop", "help"})
CLOSED_WHILE_STARTING = "The agent was closed while it started."


class CodexSession:
    """One app-server process and its conversation."""

    def __init__(
        self,
        home: Path,
        spec: LaunchSpec,
        decide: ToolCallDecider,
        ask: QuestionAsker,
        log_call: CallLogger | None,
        deps: CodexDeps,
    ) -> None:
        """Hold what to launch; nothing runs until start()."""
        self._spec, self._deps, self._home = spec, deps, home
        self._gate_args = (decide, log_call)
        self._limits = limits_outside_claude(spec.role)
        self._agent_id = spec.agent_id or f"codex-{spec.session_id or spec.resume}"
        asks = OpenAsks()
        requests = Requests(asks, ask, self._gate(), spec.cwd)
        self._chat = Conversation(deps, self._agent_id, asks, requests, signed_out_words(home))
        self._threads = Threads(home, self._agent_id, self._limits)
        self._link: Connection | None = None
        self._watching: asyncio.Task | None = None
        self._gone_reason = ""
        self._closing: asyncio.Task | None = None

    async def start(self) -> None:
        """Start app-server and open (or resume) the thread.

        Raises:
            SessionError: It didn't start, isn't signed in, doesn't list the model or
                didn't take Signal's settings.
        """
        await self._threads.clean()
        self._refuse_if_closing()
        self._threads.servers = self._deps.servers(self._spec)
        self._chat.requests.servers = frozenset(self._threads.servers)
        chat = self._chat
        argv = (*self._deps.codex, *self._threads.flags, *self._deps.extra_argv)
        env = self._threads.env(self._spec)
        chat.peer = JsonRpcPeer(argv, self._spec.cwd, env, chat.on_request, chat.on_notification)
        try:
            await chat.peer.start()
        except OSError as error:
            raise SessionError(f"Codex couldn't be started: {error}") from error
        if self._closing is not None:  # A close overtook the spawn and may have missed it.
            await close_process(chat.peer, self._agent_id)
        self._refuse_if_closing()
        self._watching = asyncio.create_task(self._watch_exit(chat.peer))
        self._link = Connection(chat.peer, self._deps.control_timeout_s)
        await self._link.initialize()
        self._refuse_if_closing()
        if not await self._link.is_signed_in():
            raise SessionError(signed_out_words(self._home))
        self._refuse_if_closing()
        await self._check_model(self._spec.model)
        self._refuse_if_closing()
        await self._threads.open(chat, self._link, self._spec)
        self._refuse_if_closing()

    async def send(self, prompt: str) -> None:
        """Start a turn with one user message.

        Raises:
            SessionError: Codex isn't running, or a turn is.
        """
        turn = self._new_turn()
        params = {"threadId": turn.thread_id, "input": [{"type": "text", "text": prompt}]}
        if self._spec.model is not None:
            params["model"] = self._spec.model
        self._chat.begin(turn, self._chat.run(turn, "turn/start", params))

    async def compact(self) -> None:
        """Compact in a turn of its own."""
        turn = self._new_turn(is_compaction=True)
        self._chat.begin(turn, compaction(self._chat, turn))

    async def clear(self) -> None:
        """Open a new thread in the same process, in a turn of its own."""
        turn = self._new_turn()
        link, spec = self._link, self._spec
        self._chat.begin(turn, clearing(self._chat, turn, self._threads, link, spec))

    async def events(self) -> AsyncIterator[AgentEvent]:
        """Every event until the process is gone.

        Raises:
            SessionError: It went away without being closed; the message says why.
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
        # Imported here: adapter imports this module.
        from claude_sessions.agents.codex.adapter import check_mode

        self._spec = dataclasses.replace(self._spec, permission_mode=check_mode(mode))
        self._chat.requests.gate = self._gate()

    async def set_model(self, model: str) -> None:
        """Run later turns on `model`.

        Raises:
            SessionError: Codex doesn't list it; the agent keeps its model.
        """
        self._running_link()
        await self._check_model(model)
        self._spec = dataclasses.replace(self._spec, model=model)

    async def commands(self) -> list[CommandInfo]:
        """Signal's session commands; Codex has none of its own here."""
        return session_commands("codex", SESSION_COMMANDS)

    async def close(self) -> None:
        """Stop Codex and everything it started. Safe to call more than once.

        Raises:
            SessionError: Some of its processes are still alive.
        """
        last = self._closing
        if last is None or (last.done() and last.exception()):  # A failed close tries again.
            self._closing = asyncio.create_task(shut_down(self._chat, self._agent_id))
        await asyncio.shield(self._closing)

    async def _watch_exit(self, peer: JsonRpcPeer) -> None:
        """End events() once the process is gone, after the open turn's end."""
        self._gone_reason = await wait_gone(self._chat, peer, self._agent_id)
        self._chat.events.put_nowait(None)

    async def _check_model(self, model: str | None) -> None:
        if model is not None and model not in await self._link.models():
            raise SessionError(unknown_model_words(model))

    def _gate(self):
        return self._deps.gate(self._spec, self._limits, *self._gate_args)

    def _new_turn(self, is_compaction: bool = False) -> CodexTurn:
        self._running_link()
        if self._chat.turn is not None:
            raise SessionError("A turn is already running.")
        return CodexTurn(self._chat.thread_id, is_compaction)

    def _running_link(self) -> Connection:
        """The connection, or SessionError when Codex isn't running."""
        # Ask the peer, not the watcher: a turn begun after it closed would end after events() did.
        is_gone = self._link is None or self._closing is not None or self._link.peer.is_closed
        if is_gone or not self._chat.thread_id:
            raise SessionError(NOT_RUNNING)
        return self._link

    def _refuse_if_closing(self) -> None:
        if self._closing is not None:
            raise SessionError(CLOSED_WHILE_STARTING)

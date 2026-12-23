"""Threads: what an agent's app-server is started with, and putting a thread into use.

Start, resume and clear all send the same parameters and check the reply before any turn.
"""

import asyncio
from collections.abc import Mapping
from pathlib import Path

from claude_sessions.agents.adapter import LaunchSpec
from claude_sessions.agents.agent_process import close_process
from claude_sessions.agents.codex.connect import Connection, NotSaved
from claude_sessions.agents.codex.conversation import Conversation
from claude_sessions.agents.codex.home import clean_home
from claude_sessions.agents.codex.launch import FLAGS, check_reply, process_env, thread_params
from claude_sessions.agents.codex.profile import filesystem_rules, signal_checkouts
from claude_sessions.agents.codex.words import NOT_SAVED_TEXT
from claude_sessions.agents.events import AssistantText, SessionIdentified
from claude_sessions.config import REPO_ROOT
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.models.model_ceiling import main_checkout
from claude_sessions.roles import RoleLimits


class Threads:
    """One agent's threads.

    Attributes:
        servers: Signal's MCP servers for it, set before the first thread.
    """

    flags = FLAGS

    def __init__(self, home: Path, agent_id: str, limits: RoleLimits) -> None:
        self.servers: Mapping[str, Mapping] = {}
        self._home, self._agent_id, self._limits = home, agent_id, limits

    async def clean(self) -> None:
        """Make the Codex home safe to start a thread from.

        Raises:
            SessionError: It can't be.
        """
        try:
            await asyncio.to_thread(clean_home, self._home)
        except OSError as error:
            raise SessionError(f"Signal's Codex folder can't be made safe: {error}") from error

    def env(self, spec: LaunchSpec) -> dict[str, str]:
        """app-server's environment."""
        return process_env(spec, self._agent_id, self._home)

    async def open(self, chat: Conversation, link: Connection, spec: LaunchSpec) -> None:
        """At start: resume the saved thread, else start one.

        Raises:
            SessionError: Codex refused, or didn't take Signal's settings.
        """
        params = self._params(spec)
        is_lost = False
        if spec.resume is None:
            reply = await link.start_thread(params)
        else:
            try:
                reply = await link.resume_thread(spec.resume, params)
            except NotSaved:
                is_lost = True
                reply = await link.start_thread(params)
        await self._use(chat, link, reply, params)
        if is_lost:
            chat.events.put_nowait(AssistantText(NOT_SAVED_TEXT))

    async def clear(self, chat: Conversation, link: Connection, spec: LaunchSpec) -> None:
        """A new thread, after the home was cleaned: a rule planted there would be read.

        Raises:
            SessionError: As open().
        """
        await self.clean()
        params = self._params(spec)
        await self._use(chat, link, await link.start_thread(params), params)

    async def _use(
        self, chat: Conversation, link: Connection, reply: Mapping, params: Mapping
    ) -> None:
        try:
            thread_id = check_reply(reply, params, link.version)
        except SessionError:
            await close_process(link.peer, self._agent_id)
            raise
        chat.thread_id = thread_id
        chat.events.put_nowait(SessionIdentified(thread_id))

    def _params(self, spec: LaunchSpec) -> dict:
        checkouts = signal_checkouts(main_checkout(REPO_ROOT))
        can_edit = self._limits.is_allowed("Edit")
        rules = filesystem_rules(spec.cwd.resolve(), self._home, can_edit, checkouts)
        return thread_params(spec, spec.model, rules, self.servers)

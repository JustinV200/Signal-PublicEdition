"""HelperTable: what AgentTable keeps for helpers (daemon.helpers) and for starting a job
again elsewhere (daemon.fallback)."""

import asyncio
import logging

from claude_sessions.daemon.lifecycle import RELOAD_PROMPT, RESTART_PROMPT
from claude_sessions.daemon.session import (
    RETRY_PREFIX,
    AgentRole,
    ManagedSession,
    SessionError,
    SessionRecord,
)
from claude_sessions.models import has_other_sources

logger = logging.getLogger(__name__)

REMOVED_WORDS = "[Signal helper {id}] was removed before it reported."


class HelperTable:
    """A mixin of AgentTable, which has the sessions."""

    _sessions: dict[str, ManagedSession]

    def __init__(self) -> None:
        # Held from picking a helper's model to launching it, so two can't take one local slot.
        self.helper_lock = asyncio.Lock()
        # Helpers waiting for the local model.
        self.helper_waits: set[asyncio.Task] = set()
        # Agents being removed (ids are never reused): no helper starts for one.
        self.removing: set[str] = set()
        # Agents daemon.fallback is moving: no switch of models starts for one.
        self.falling_back: set[str] = set()

    def helpers_of(self, agent_id: str) -> list[ManagedSession]:
        """The agent's helpers, finished ones included."""
        return [
            session
            for session in self._sessions.values()
            if session.record.role is AgentRole.HELPER and session.record.parent == agent_id
        ]

    def cancel_helper_waits(self) -> None:
        """Drop the waits for the local model (daemon shutdown)."""
        for waiting in self.helper_waits:
            waiting.cancel()

    async def remove_helpers(self, agent_id: str) -> None:
        """Remove the agent's helpers, which go when it does."""
        self.removing.add(agent_id)
        for helper in self.helpers_of(agent_id):
            await self.remove(helper.record.id)

    def keep_prompt(self, record: SessionRecord, prompt: str) -> None:
        """Keep the job's first message, to start it again elsewhere without a model's notes."""
        if has_other_sources():
            record.work.prompt = prompt

    def note_later(self, session: ManagedSession, message: str) -> None:
        """Keep a message sent after the job's first one, for a replacement to read.

        Signal's own retry, reload and restart prompts aren't kept, and nothing is while
        only Claude is on. A private agent's messages are never put on the record.
        """
        record = session.record
        is_own = message in (RELOAD_PROMPT, RESTART_PROMPT) or message.startswith(RETRY_PREFIX)
        if is_own or record.is_private or not record.work.prompt:
            return
        if record.role in (AgentRole.MANAGER, AgentRole.HELPER) and has_other_sources():
            record.work.add_later(message)
            self._save()  # A queued one must survive a daemon restart.

    async def tell_removed(self, record: SessionRecord) -> None:
        """One line to the manager whose open helper was removed."""
        if record.role is not AgentRole.HELPER or not record.work.is_open:
            return
        parent = self._sessions.get(record.parent)
        if parent is None or record.parent in self.removing or not parent.is_live:
            return
        try:
            await self.send(record.parent, REMOVED_WORDS.format(id=record.id))
        except SessionError:
            logger.warning("Couldn't tell %s its helper was removed", record.parent, exc_info=True)

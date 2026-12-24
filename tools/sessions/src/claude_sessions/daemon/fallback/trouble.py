"""Watch: a local job that couldn't run is moved without being asked.

The agent's process ended (the server is gone, the model won't load), a turn failed twice
in a row (the first is tried again), or its context is full after a compaction. A turn that
succeeds is never a reason, whatever it says: a failed review moves nothing.
"""

import logging
import time
from typing import TYPE_CHECKING, Any

from signal_untrusted import escape_triggers

from claude_sessions.daemon.fallback.move import fall_back
from claude_sessions.daemon.session import (
    RETRY_PROMPT,
    AgentRole,
    ManagedSession,
    SessionError,
    SessionState,
)
from claude_sessions.models import Source, source_of

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

# How full a compacted context must be to count as full.
FULL_PCT = 95
MAX_REASON_CHARS = 150
FULL_REASON = "its context was full"
# How long a move that was refused isn't tried again, unless a turn succeeds first.
REFUSED_FOR_S = 10 * 60


class Watch:
    """What the service remembers between events."""

    def __init__(self) -> None:
        # Agent id -> the turn that failed, until a turn succeeds.
        self._failed: dict[str, str] = {}
        # Agents that couldn't be moved -> when; not tried again for a while.
        self._refused: dict[str, float] = {}

    async def check(self, manager: "SessionManager", event: dict[str, Any]) -> str | None:
        """Act on one `state` or `ctx` event.

        Returns:
            None when the agent was moved or is trying again, so nothing is to be reported;
            else a sentence to add to a failure report ("" for none).
        """
        session = manager.by_id().get(event["agent"])
        if session is None or not _is_watched(session):
            return ""
        if event["type"] == "ctx":
            is_full = session.record.compaction_count and (event["pct"] or 0) >= FULL_PCT
            if not is_full or session.record.state in (SessionState.IDLE, SessionState.STOPPED):
                return ""
            return await self._move(manager, session, FULL_REASON)
        if event["state"] == SessionState.IDLE:
            self._failed.pop(session.record.id, None)
            self._refused.pop(session.record.id, None)
        # A Stop since the failure wins: a stopped job is never moved by itself.
        is_stopped = session.record.state is SessionState.STOPPED
        if event["state"] != SessionState.ERROR or is_stopped:
            return ""
        return await self._turn_failed(manager, session, event)

    async def _turn_failed(
        self, manager: "SessionManager", session: ManagedSession, event: dict[str, Any]
    ) -> str | None:
        agent_id, turn_id = session.record.id, event["turn_id"]
        error = " ".join(str(event["error"] or "").split())[:MAX_REASON_CHARS].rstrip(".!? ")
        if session.agent is None:  # Its process is gone, or never started.
            return await self._move(manager, session, f"it stopped: {error}")
        # No turn id, or the same one: the state told again, not another failure.
        if turn_id is None or turn_id == self._failed.get(agent_id):
            return None if agent_id in self._failed else ""
        if agent_id in self._failed:
            return await self._move(manager, session, f"it failed twice: {error}")
        self._failed[agent_id] = turn_id
        if session.record.state is SessionState.ERROR:  # Else a queued message already runs.
            try:
                prompt = RETRY_PROMPT.format(error=escape_triggers(f"{error}."))
                await manager.send(agent_id, prompt)
            except SessionError:
                return await self._move(manager, session, f"it failed: {error}")
        return None

    async def _move(
        self, manager: "SessionManager", session: ManagedSession, reason: str
    ) -> str | None:
        """fall_back, or in words why not."""
        agent_id = session.record.id
        try:
            refused_at = self._refused.get(agent_id)
            if refused_at is None or time.monotonic() - refused_at >= REFUSED_FOR_S:
                await fall_back(manager, agent_id, reason)
                return None
        except SessionError as refused:
            self._refused[agent_id] = time.monotonic()
            words = f"Signal couldn't move it off the local model: {refused}"
            logger.warning("Agent %s: %s", agent_id, words)
            if session.record.role is AgentRole.MANAGER:  # A helper's goes in its report.
                manager.publish(agent_id, None, "note", {"text": words, "priority": "low"})
            return f"({words})"
        return ""


def _is_watched(session: ManagedSession) -> bool:
    """A manager or helper still on its first, local model, with a process or a failure.

    One switching models is left alone: the switch decides what it runs on. A private job
    is never moved or sent again by itself: its edits may already be made. Nor is a manager the
    owner set up by name, or one that may not have got its first message: the owner decides.
    """
    record = session.record
    return (
        record.role in (AgentRole.MANAGER, AgentRole.HELPER)
        and not record.is_private
        and not record.named
        and not record.room_policy
        and record.work.moved_from is None
        and not record.work.is_waiting
        and session.hold is None
        and not record.is_sending_first
        and source_of(record.model) is Source.LOCAL
    )

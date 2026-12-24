"""AdoptTable: taking over a Claude Code session that is open elsewhere (SessionManager.adopt).

A base of SessionManager, kept apart so manager.py stays about the daemon's own agents.
"""

import asyncio
import dataclasses
import logging
from typing import Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.adopt import (
    ADOPTED_NOTICE,
    ClaudeDirs,
    LiveAdapter,
    find_live_session,
    refuse_record_open_elsewhere,
)
from claude_sessions.daemon.agent_table import AgentTable
from claude_sessions.daemon.lookup import find_main, find_readoptable
from claude_sessions.daemon.records import adopted_record
from claude_sessions.daemon.room_mark import RoomMark
from claude_sessions.daemon.session import (
    ManagedSession,
    SessionRecord,
    refuse_live_room_run,
    refuse_room_transcript,
    refuse_switching,
    session_status,
)

logger = logging.getLogger(__name__)


class AdoptTable(AgentTable):
    """AgentTable plus adopting a live session."""

    async def adopt(
        self,
        pid: int | None,
        claude_session_id: str | None,
        prompt: str | None = None,
        mark: RoomMark | None = None,
    ) -> dict[str, Any]:
        """Adopt a Claude Code session open in VS Code or a terminal as a manager under main.

        Spec 7.3: messages go to its inbox and its replies stream one block at a
        time (daemon.adopt). Adopting it again after a stop or a daemon restart
        reuses its record, so it keeps its agent id.

        Args:
            pid: The session's process id, or None.
            claude_session_id: Its Claude session id, or None (exactly one is given).
            prompt: Its first message; ADOPTED_NOTICE when None.
            mark: What the prompt's text marks it with, or None.

        Returns:
            The adopted agent's status (state "working").

        Raises:
            SessionError: No open session matches, its folder is outside the repo
                roots, or it is already an agent here (AdoptError for the first).
        """
        dirs = ClaudeDirs.default()
        live = await asyncio.to_thread(find_live_session, dirs.sessions_dir, pid, claude_session_id)
        refuse_live_room_run(self._sessions.values(), live.session_id)
        await refuse_room_transcript(live.session_id)
        cwd = self._contained(live.cwd)
        spec = LaunchSpec(cwd, None, "default", resume=live.session_id)
        earlier = find_readoptable(self._sessions, live.session_id)
        main = find_main(self._sessions.values())
        refuse_switching(earlier)  # No await from here to admit.
        record = earlier.record if earlier else adopted_record(spec, self._deps.clock(), live, main)
        # A peer can't compact or clear it; a takeover (resume) gets the normal deps back.
        session_deps = dataclasses.replace(
            self._session_deps, adapter=LiveAdapter(live, dirs), can_control=False
        )
        if earlier is None:
            self.start_mark(record)
        session = ManagedSession(record, session_deps)
        is_newly_marked = self.admit(session, mark)
        session.launch(prompt or ADOPTED_NOTICE, spec)
        if is_newly_marked:
            self.publish_mark(record)
        logger.info("Adopted live session pid %d as %s", live.pid, record.id)
        return session_status(session, 0)

    async def refuse_if_open_elsewhere(self, record: SessionRecord) -> None:
        """Refuse a conversation that VS Code or a terminal has open."""
        await refuse_record_open_elsewhere(record, self._sessions)

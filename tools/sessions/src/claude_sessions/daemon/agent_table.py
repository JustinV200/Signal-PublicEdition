"""AgentTable: the daemon's agents by id, their persistence, and the read-only views of them.

The SessionManager (manager.py) subclasses it and adds the operations that
change agents (create, send, resume, adopt, stop, remove, ...). Kept apart so
each file stays about one thing: this one holds and shows the agents, the
manager acts on them. Marking them (daemon.room_text.RoomTable) and their
needs_owner flag (daemon.tasks.NeedsOwner) are mixed in, as are private agents and subscribe
(daemon.private.table) and the read-only accessors of what the daemon was built with
(table_deps.TableDeps).
"""

import asyncio
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from claude_sessions.daemon.deps import ManagerDeps
from claude_sessions.daemon.helper_table import HelperTable
from claude_sessions.daemon.private.table import PrivateTable, note_restart
from claude_sessions.daemon.records import demote_extra_mains
from claude_sessions.daemon.room_text import RoomTable
from claude_sessions.daemon.session import (
    CLOSING_WORDS,
    WAIT_MARKER,
    AgentRole,
    ManagedSession,
    SessionDeps,
    SessionError,
    SessionRecord,
    SessionState,
    session_status,
    session_summary,
)
from claude_sessions.daemon.table_deps import TableDeps
from claude_sessions.daemon.tasks import NeedsOwner
from claude_sessions.daemon.tree import build_tree
from claude_sessions.daemon.usage_report import UsageReporter
from claude_sessions.repos import RepoNotFoundError, require_inside_roots

logger = logging.getLogger(__name__)

DEFAULT_LAST_N = 3
# Bus events that are a visible chat message from an agent (a reply is counted by the reader).
VISIBLE_EVENT_KINDS = frozenset({"question", "approval"})
_LIVE_STATES = frozenset(
    {
        SessionState.IDLE,
        SessionState.WORKING,
        SessionState.AWAITING_PERMISSION,
        SessionState.ASKING,
    }
)


class AgentTable(TableDeps, RoomTable, NeedsOwner, HelperTable, PrivateTable):
    """Every managed session, keyed by managed id, with load, save and the views."""

    def __init__(self, deps: ManagerDeps) -> None:
        """Create an empty table; call load() to restore persisted sessions."""
        HelperTable.__init__(self)
        self._deps = deps
        self._usage_reporter = UsageReporter()
        self._session_deps = SessionDeps(
            deps.adapter,
            deps.approver,
            deps.notifier,
            self._save,
            deps.clock,
            deps.bus,
            questions=deps.questions,
            usage_reporter=self._usage_reporter,
            throttled_mode=deps.throttled_mode,
            private_root=deps.store.private_root,
            is_closing=lambda: self.is_closing,
            listed_commands=deps.listed_commands,
        )
        self.is_closing = False  # Set for good by stop_all.
        self._sessions: dict[str, ManagedSession] = {}
        # The owner's own starts (daemon.owner_start); None in a daemon built without them.
        self.owner_starts = deps.owner_starts
        # The newest needs_owner time given out, and who main has been told about.
        self.last_raised = 0.0
        self.needs_owner_told: set[str] = set()
        deps.bus.add_observer(self._count_visible)

    # Defined before list() below: inside the class body that name hides the builtin `list`.
    def _waits_of(self, agent_id: str) -> list[dict[str, Any]]:
        """The agent's open waits for its node; none in a daemon built without waits."""
        return self._deps.waits.views(agent_id) if self._deps.waits is not None else []

    def cancel_waits(self, agent_id: str) -> int:
        """End the agent's waits; returns how many (0 in a daemon built without waits)."""
        waits = self._deps.waits
        return waits.cancel_for_agent(agent_id) if waits is not None else 0

    async def settle_wait(self, session: ManagedSession, message: str) -> None:
        """For a named manager's fired wait: let one still being made get its id, so
        expects_wait can tell. Call it outside the agent's lock: a Stop or new chat goes on."""
        is_wait = session.record.named and message.startswith(WAIT_MARKER)
        if is_wait and self._deps.waits is not None:
            await self._deps.waits.settle(session.record.id, message)

    def expects_wait(self, agent_id: str, message: str) -> bool:
        """Whether a fired wait's message is one the agent still waits for (daemon.waits)."""
        return self._deps.waits is None or self._deps.waits.expects(agent_id, message)

    def load(self) -> None:
        """Restore records from the store, marking formerly live sessions stopped."""
        records = self._deps.store.load()
        demote_extra_mains(records)
        for record in records:
            note_restart(record, record.state in _LIVE_STATES)
            if record.state in _LIVE_STATES:
                record.state = SessionState.STOPPED
            self._sessions[record.id] = ManagedSession(record, self._session_deps)
        logger.info("Loaded %d agents", len(self._sessions))
        self._save()

    def add_session(self, record: SessionRecord) -> ManagedSession:
        """Wrap a new record in a session and store it (the caller launches it; launch saves).

        Used by daemon services that create agents themselves (daemon.rooms).
        """
        session = ManagedSession(record, self._session_deps)
        self._sessions[record.id] = session
        return session

    def forget(self, agent_id: str) -> None:
        """Drop a record that has nothing running, at once (a daemon start's leftovers)."""
        del self._sessions[agent_id]
        self._deps.bus.forget(agent_id)
        self._save()

    def all_sessions(self) -> list[ManagedSession]:
        """Every managed session, for services that look agents up by role or tag."""
        return list(self._sessions.values())

    @property
    def session_deps(self) -> SessionDeps:
        """What a ManagedSession is built with (daemon.helpers creates them)."""
        return self._session_deps

    def save(self) -> None:
        """Persist every record, for services that change one (see _save)."""
        self._save()

    def publish(self, agent_id: str, turn_id: str | None, kind: str, payload: dict) -> None:
        """Publish an event on the agents' stream, for services that raise their own."""
        self._deps.bus.publish(agent_id, turn_id, kind, payload)

    def add_bus_observer(self, observer: Callable[[dict[str, Any]], None]) -> None:
        """Call observer with every event the agents publish (see EventBus.add_observer)."""
        self._deps.bus.add_observer(observer)

    def status(self, session_id: str, last_n: int = DEFAULT_LAST_N) -> dict[str, Any]:
        """A session's status with its newest last_n assistant texts.

        Raises:
            SessionError: No session has this id.
        """
        return session_status(self._get(session_id), last_n, self._waits_of(session_id))

    def session(self, agent_id: str) -> ManagedSession:
        """The agent's ManagedSession, for daemon services that act on it (context keeper).

        Raises:
            SessionError: No agent has this id.
        """
        return self._get(agent_id)

    def tree(self) -> dict[str, Any]:
        """Every agent as a tree: main, then its managers (see daemon.tree.build_tree)."""
        return build_tree(self._sessions.values(), self._waits_of, self._deps.clock())

    def note_interaction(self, agent_id: str, *, is_owner_message: bool = False) -> None:
        """Stamp the agent's last_interaction_at with now and save; updated_at is untouched.

        Args:
            agent_id: The agent's id.
            is_owner_message: The owner wrote to it or answered it, so it no longer needs the owner.

        Raises:
            SessionError: No agent has this id.
        """
        session = self._get(agent_id)
        record = session.record
        record.last_interaction_at = self._deps.clock()
        # The line a failed switch left goes with the owner's next message.
        if is_owner_message and session.switch_note is not None:
            session.switch_note = None
            session.publish_state()
        was_flagged = is_owner_message and record.needs_owner_at is not None
        if was_flagged:
            record.needs_owner_at = None
        self._save()
        if was_flagged:
            self.publish_needs_owner(agent_id)

    def set_pinned(self, agent_id: str, is_pinned: bool) -> dict[str, Any]:
        """Pin the agent (keeping an earlier pin time) or unpin it, and save.

        Returns:
            {"id", "pinned"}.

        Raises:
            SessionError: No agent has this id, or it is main.
        """
        record = self._get(agent_id).record
        if record.role is AgentRole.MAIN:
            raise SessionError("Main is always at the top; it can't be pinned.")
        if not is_pinned:
            record.pinned_at = None
        elif record.pinned_at is None:
            record.pinned_at = self._deps.clock()
        self._save()
        return {"id": agent_id, "pinned": is_pinned}

    def mark_read(self, agent_id: str | None) -> dict[str, Any]:
        """Mark one agent's messages (every agent's when None) as seen, and save.

        Returns:
            {"read": [the agent ids marked]}.

        Raises:
            SessionError: No agent has this id.
        """
        sessions = list(self._sessions.values()) if agent_id is None else [self._get(agent_id)]
        for session in sessions:
            session.record.last_read_message_id = session.record.message_seq
        self._save()
        return {"read": [session.record.id for session in sessions]}

    def _count_visible(self, event: dict[str, Any]) -> None:
        """Bus observer: a question or approval request is a visible message (unknown ids skip)."""
        session = self._sessions.get(event["agent"])
        if event["type"] in VISIBLE_EVENT_KINDS and session is not None:
            session.record.note_message(self._deps.clock())
            self._save()

    def list(self) -> list[dict[str, Any]]:
        """Summaries of every managed session, most recently updated first."""
        sessions = sorted(self._sessions.values(), key=lambda s: s.record.updated_at, reverse=True)
        return [session_summary(session) for session in sessions]

    def refuse_closing(self) -> None:
        """Refuse to start or make an agent while the daemon stops.

        Raises:
            SessionError: stop_all has begun.
        """
        if self.is_closing:
            raise SessionError(CLOSING_WORDS)

    async def stop_all(self) -> None:
        """Stop every live session, then send the last usage reports (daemon shutdown).

        No process starts from here on (ManagedSession.launch refuses).
        """
        self.is_closing = True
        self.throttled_mode.close()  # First, so an agent that stops doesn't start a waiting one.
        self.cancel_helper_waits()
        # A held one too: between two processes it isn't live, and must not start one after.
        live = [s for s in self._sessions.values() if s.is_live or s.hold is not None]
        await asyncio.gather(*(session.stop(keeps_first=True) for session in live))
        if self._deps.waits is not None:
            await self._deps.waits.close()
        await self.close_usage_reports()

    async def close_usage_reports(self) -> None:
        """Wait until every queued usage report has been sent."""
        await self._usage_reporter.close()

    def _get(self, session_id: str) -> ManagedSession:
        """The session with this managed id, or SessionError."""
        session = self._sessions.get(session_id)
        if session is None:
            raise SessionError(
                f"No managed session {session_id!r}; list_managed_sessions shows them."
            )
        return session

    def _contained(self, folder: str | Path) -> Path:
        """The folder fully resolved, or SessionError unless it is a local folder inside a root."""
        try:
            return require_inside_roots(folder, self._deps.repo_roots)
        except RepoNotFoundError as error:
            raise SessionError(str(error)) from error

    contained = _contained

    def _save(self) -> None:
        """Persist every record; a failed write is logged and retried on the next change."""
        try:
            self._deps.store.save(session.record for session in self._sessions.values())
        except OSError:
            logger.exception("Couldn't save the sessions file; sessions keep running in memory")

"""PrivateTable: the part of AgentTable that keeps private agents and what subscribers see.

A mixin of daemon.agent_table.AgentTable, which supplies _sessions, _deps, _save,
_save_marks, add_session and tree. See README.md.
"""

from claude_sessions.daemon.events import CONSOLE_CLIENT, Subscription, build_snapshot
from claude_sessions.daemon.private.hide import without_private
from claude_sessions.daemon.session import ManagedSession, SessionError, SessionRecord

RESTARTED_WORDS = "the daemon restarted"


class PrivateTable:
    """Private agents, for the table of agents."""

    def subscribe(self, client: str) -> Subscription:
        """Subscribe to every agent's events: the snapshot (tree and recent messages), then live.

        A console's snapshot ends with the requests still waiting, since one that restarted lost
        its cards. Others only act on new requests, so they don't get them again.

        Args:
            client: Who subscribes ("console", "voice", "rcs" or "other"). Only the console
                is told anything about a private agent.

        Returns:
            The subscription; the caller closes it.
        """
        sees_private = client == CONSOLE_CLIENT
        saved = {
            agent_id: session.record.last_texts
            for agent_id, session in self._sessions.items()
            if sees_private or not session.record.is_private
        }
        tree = self.tree() if sees_private else without_private(self.tree())
        # No await between the snapshot and subscribing, so no event falls between them.
        snapshot = build_snapshot(tree, saved, self._deps.bus)
        if client == CONSOLE_CLIENT:
            snapshot += self._deps.bus.waiting.lines()
        return self._deps.bus.subscribe(client, snapshot, sees_private=sees_private)

    def keep_private(self, record: SessionRecord) -> ManagedSession:
        """Add a new private agent and save it, before anything is launched.

        Raises:
            SessionError: It couldn't be saved; it isn't in the table.
        """
        session = self.add_session(record)
        try:
            self._save_marks()
        except SessionError:
            del self._sessions[record.id]
            raise
        return session

    def is_about_private(self, op: str, args: dict) -> bool:
        """Whether a request concerns a private agent, so its refusal may quote that job."""
        named = {args.get(key) for key in ("id", "agent", "session")}
        return op == "private_start" or any(
            session.record.is_private
            and not named.isdisjoint((session.record.id, session.record.claude_session_id))
            for session in self._sessions.values()
        )

    def save_private(self) -> None:
        """Save after a change to a private agent's job."""
        self._save()


def note_restart(record: SessionRecord, was_live: bool) -> None:
    """A daemon start: a job whose first prompt never arrived waits to be started again.

    One the owner stopped, or whose start failed, stays as it is.
    """
    job = record.private
    if job is None or job.first_prompt is None:
        return
    if job.waiting_for is not None or (was_live and not job.is_held):
        job.waiting_for = RESTARTED_WORDS

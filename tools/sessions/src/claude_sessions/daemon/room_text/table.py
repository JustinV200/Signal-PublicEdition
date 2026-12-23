"""RoomTable: the part of AgentTable that marks agents and saves the mark first.

A mixin of daemon.agent_table.AgentTable, which supplies _sessions, _deps,
_session_deps, _contained and _save. Marks are on disk before text is delivered or
shown, so both ways of marking save with the store directly and fail loudly
(AgentTable._save only logs).
"""

import asyncio

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.lifecycle.local_data import closed_record
from claude_sessions.daemon.lookup import find_by_ref
from claude_sessions.daemon.records import new_record
from claude_sessions.daemon.room_mark import Cause, RoomMark, mark_words
from claude_sessions.daemon.room_text.rules import TextOrigin, incoming_mark
from claude_sessions.daemon.session import (
    AgentRole,
    ManagedSession,
    SessionError,
    SessionRecord,
)

_SAVE_FAILED = "Couldn't save this agent's room mark, so nothing was sent or shown. Try again."


class RoomTable:
    """Marking, for the table of agents."""

    def incoming_mark(self, origin: TextOrigin, *, is_new: bool = False) -> RoomMark | None:
        """The mark text from `origin` gives its target (see rules.incoming_mark)."""
        return incoming_mark(self._sessions, origin, self._deps.clock(), is_new=is_new)

    def by_id(self) -> dict[str, ManagedSession]:
        """Sessions by managed id, as the room_text rules take them."""
        return {session.record.id: session for session in self.all_sessions()}

    def remembers_room_text(self, claude_session_id: str) -> bool:
        """Whether this conversation is remembered with a mark that spreads, record or not."""
        past = self._deps.store.past(claude_session_id)
        return past is not None and past.mark is not None and past.mark.does_spread

    def set_room_mark(self, ref: str, mark: RoomMark | None) -> None:
        """Mark a live agent and save, before anything is sent or shown.

        It saves whenever it is given a mark, changed or not: after a failed save the
        mark is in memory only, and a retry must not deliver without it.

        Args:
            ref: A managed id or Claude session id; an unknown one does nothing.
            mark: The mark, or None to do nothing.

        Raises:
            SessionError: It couldn't be saved; the mark stays in memory.
        """
        session = None if mark is None else find_by_ref(self._sessions, ref)
        if session is None:
            return
        if session.record.add_mark(mark):
            self.publish_mark(session.record)
        self._save_marks()

    def admit(self, session: ManagedSession, mark: RoomMark | None) -> bool:
        """Put an agent about to be launched in the table, marked and saved.

        Call it right before launch(), with no await in between.

        Args:
            session: The agent; it takes what its conversation is remembered as, then mark.
            mark: What the text it is being launched with gives it, or None.

        Returns:
            True when the mark changed; the caller publishes it after the launch.

        Raises:
            SessionError: It couldn't be saved. The table is as it was, so launch nothing.
        """
        record = session.record
        past = self._deps.store.past(record.claude_session_id)
        changed = record.add_mark(past.mark) if past else False
        changed = record.add_mark(mark) or changed
        previous = self._sessions.get(record.id)
        self._sessions[record.id] = session
        if record.room_mark is not None or record.owner_request is not None:
            try:
                self._save_marks()
            except SessionError:
                if previous is None:
                    del self._sessions[record.id]
                else:
                    self._sessions[record.id] = previous
                raise
        return changed

    def publish_mark(self, record: SessionRecord) -> None:
        """Say in the agent's chat that it is marked."""
        if record.room_mark is not None:
            note = {"text": mark_words(record.room_mark), "priority": "low"}
            self._deps.bus.publish(record.id, None, "note", note)

    async def _adopt_transcript(self, claude_session_id: str) -> tuple[ManagedSession, bool]:
        """Create a managed record for an existing, unmanaged Claude session (resume's path).

        The record goes in the table at once, which stops two resumes of one session.

        Returns:
            The session, and whether this call made its record.

        Raises:
            SessionError: No transcript is found, or its folder is outside the roots.
        """
        closed = closed_record(self._deps.store.folder, claude_session_id)
        # Not when the agent is back already: its old conversation can't be a second one.
        if closed is not None and closed.id not in self._sessions:
            session = ManagedSession(closed, self._session_deps)
            self._sessions[closed.id] = session
            return session, True
        cwd = await asyncio.to_thread(self._deps.find_transcript_cwd, claude_session_id)
        if cwd is None:
            raise SessionError(
                f"No Claude session {claude_session_id!r} found in ~/.claude/projects; "
                "list_sessions shows the existing ones."
            )
        # A concurrent resume of the same id may have adopted it while we looked.
        existing = find_by_ref(self._sessions, claude_session_id)
        if existing is not None:
            return existing, False
        # A transcript's cwd is data from disk; it gets the same check as a caller's path.
        spec = LaunchSpec(self._contained(cwd), None, "default", resume=claude_session_id)
        record = new_record(spec, self._deps.clock())
        record.role = AgentRole.ADOPTED
        self.start_mark(record)
        session = ManagedSession(record, self._session_deps)
        self._sessions[record.id] = session
        return session, True

    def _drop_unlaunched(self, agent_id: str) -> None:
        """Forget a record made for a launch that failed. One that is live by now stays,
        and one already removed is left alone."""
        session = self._sessions.get(agent_id)
        if session is not None and not session.is_live:
            del self._sessions[agent_id]
            self._save()

    def start_mark(self, record: SessionRecord) -> None:
        """Give a record of a conversation started elsewhere what is remembered about it,
        or unknown_history when nothing is."""
        past = self._deps.store.past(record.claude_session_id)
        if past is None:
            record.add_mark(RoomMark(Cause.UNKNOWN_HISTORY, at=record.created_at))
        else:
            record.add_mark(past.mark)

    def _save_marks(self) -> None:
        try:
            self._deps.store.save(session.record for session in self._sessions.values())
        except OSError as error:
            raise SessionError(_SAVE_FAILED) from error

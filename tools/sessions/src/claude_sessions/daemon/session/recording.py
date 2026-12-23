"""SessionRecording: what a session's events write on its record about the conversation.

The base of SessionReader: the conversation's id and the room mark. While a switch of
models has let the old process go, the id is the new model's to claim and waits on the
hold (daemon.session.hold), not on the record.
"""

import logging

from claude_sessions.agents import AgentSession, ToolUse
from claude_sessions.daemon.room_mark import (
    UNREADABLE,
    Cause,
    RoomMark,
    clean_room,
    mark_words,
    room_of_call,
)
from claude_sessions.daemon.session.deps import SessionDeps
from claude_sessions.daemon.session.hold import Hold
from claude_sessions.daemon.session.record import SessionRecord

logger = logging.getLogger(__name__)


class SessionRecording:
    """The record, its dependencies and the hold, and the writes events make."""

    record: SessionRecord
    _deps: SessionDeps
    hold: Hold | None

    def _set_claude_session_id(
        self, claude_session_id: str, agent: AgentSession | None = None
    ) -> None:
        """Follow the agent if it stores the conversation under a new id (e.g. after a clear).

        Args:
            claude_session_id: The id the agent gave.
            agent: The process that gave it; only a switch needs to know which.
        """
        hold = self.hold
        if hold is not None and hold.has_let_go:
            # The awaited process's id waits on the hold; any other's is of no account.
            if claude_session_id and agent is hold.awaiting:
                hold.claude_session_id = claude_session_id
            return
        if claude_session_id and claude_session_id != self.record.claude_session_id:
            logger.info("Session %s is now Claude session %s", self.record.id, claude_session_id)
            self.record.claude_session_id = claude_session_id
            if not self._deps.can_control:
                # Open elsewhere, so it switched conversation there (/resume in VS Code):
                # Signal can't know what that one holds. The save gives a conversation
                # it does know its own mark back. Not by role: a reopened manager is
                # "adopted" too, and our own clear would mark it.
                self.record.add_mark(UNREADABLE)
            # Saved now: a crash in this turn must not forget the new conversation.
            self._deps.on_change()

    def _mark_skill_load(self, call: ToolUse) -> None:
        """Mark the agent when this call loads room text: a rooms tool that reads a room, or a
        skill imported from one.

        The event comes as the call is made, so the mark lands beside the text; the
        agent can only act on it in its next step.
        """
        room = room_of_call(call.name, call.input, self.record.repo_path)
        if room is None:
            return
        mark = RoomMark(Cause.ROOM_TEXT, clean_room(room), at=self._deps.clock())
        if self.record.add_mark(mark):
            note = {"text": mark_words(self.record.room_mark), "priority": "low"}
            self._deps.bus.publish(self.record.id, None, "note", note)
        self._deps.on_change()

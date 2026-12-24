"""The room policy on a session's record: read back, what it allows, and what is never reopened."""

import asyncio
from collections.abc import Iterable
from typing import Any

from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.daemon.session.record import AgentRole, SessionRecord
from claude_sessions.models import Source, source_of
from claude_sessions.repos import RoomAnswer, room_answer
from claude_sessions.roles import ROOM_ROLES, RoomPolicy, limits_of_room

ROOM_SESSION_WORDS = "That session answered a room, so it can't be opened as an agent."
UNSURE_SESSION_WORDS = (
    "That session's transcript is damaged or has no prompt, so it can't be checked for a room's "
    "text and can't be opened as an agent."
)
# Agents the daemon started itself, with its own prompts: a damaged transcript doesn't stop them.
OWN_ROLES = (AgentRole.MAIN, AgentRole.MANAGER, AgentRole.HELPER)


def stored_room_policy(record: SessionRecord) -> RoomPolicy | None:
    """The record's room policy, or None (none stored, or one that can't be read: the
    Claude adapter then gives the room agent no tools at all)."""
    if record.room_policy is None or record.room_origin is None:
        return None
    try:
        return RoomPolicy.from_record(record.room_origin, record.room_policy)
    except ValueError:
        return None


def name_is_room_text(record: SessionRecord) -> bool:
    """Whether the agent's name, repo, folder, branch and model may be a room member's words:
    it has a spreading mark from no later than its creation."""
    mark = record.room_mark
    if mark is None or not mark.does_spread:
        return False
    return mark.at is None or mark.at <= record.created_at


def is_outside_room(record: SessionRecord, tool_name: str) -> bool:
    """Whether the session serves a room whose limits don't allow tool_name."""
    if record.room_policy is None and record.role.value not in ROOM_ROLES:
        return False
    return not limits_of_room(stored_room_policy(record)).is_allowed(tool_name)


def refuse_room_relaunch(record: SessionRecord) -> None:
    """A room run launches once, from daemon.rooms. Resumed or restarted, it would run past its
    stop, its time limit and its lane, out of the room's reach.

    Raises:
        SessionError: The record is a room role's.
    """
    if record.role.value in ROOM_ROLES:
        raise SessionError("A room's run can't be resumed or restarted; the room starts a new one.")


async def refuse_room_transcript(claude_session_id: str, role: AgentRole | None = None) -> None:
    """Refuse a past session that answered a room, however it is asked for.

    Args:
        claude_session_id: The session to open.
        role: The role of the agent record that holds it, or None when none does.

    Raises:
        SessionError: It did; or its transcript can't tell and the daemon didn't start it.
    """
    answer = await asyncio.to_thread(room_answer, claude_session_id)
    if answer is RoomAnswer.ROOM:
        raise SessionError(ROOM_SESSION_WORDS)
    if answer is RoomAnswer.CANT_TELL and role not in OWN_ROLES:
        raise SessionError(UNSURE_SESSION_WORDS)


async def refuse_room_resume(session: Any | None, session_ref: str) -> None:
    """Refuse resuming a room's run, or a transcript that answered one.

    Args:
        session: The agent session_ref names, or None (then it is a Claude session id).
        session_ref: What the caller asked for.

    Raises:
        SessionError: See refuse_room_relaunch and refuse_room_transcript.
    """
    if session is None:
        await refuse_room_transcript(session_ref)
        return
    refuse_room_relaunch(session.record)
    # Only Claude leaves a transcript to check.
    if source_of(session.record.model) is Source.CLAUDE:
        await refuse_room_transcript(session.record.claude_session_id, session.record.role)


def refuse_live_room_run(sessions: Iterable[Any], claude_session_id: str) -> None:
    """Refuse a session a room run's record holds (its transcript may not be written yet).

    Raises:
        SessionError: ROOM_SESSION_WORDS.
    """
    for session in sessions:
        record = session.record
        if record.role.value in ROOM_ROLES and record.claude_session_id == claude_session_id:
            raise SessionError(ROOM_SESSION_WORDS)

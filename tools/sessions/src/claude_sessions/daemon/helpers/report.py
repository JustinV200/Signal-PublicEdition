"""A helper's end reaches its parent: its last reply, or its error, once.

The message is kept on the record (work.outcome) until the parent has it, so a parent that
isn't running gets it when it is.
"""

from typing import TYPE_CHECKING, Any

from signal_untrusted import escape_triggers

from claude_sessions.daemon.room_text import TextOrigin
from claude_sessions.daemon.session import (
    AgentRole,
    ManagedSession,
    SessionError,
    SessionState,
    one_at_a_time,
)

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

# The states a turn or a helper ends in.
_ENDED = (SessionState.IDLE, SessionState.ERROR, SessionState.STOPPED)
_BETWEEN_TURNS = (SessionState.IDLE, SessionState.ERROR)
NO_REPLY_WORDS = "(it wrote no reply)"
STOPPED_WORDS = "it was stopped before it finished"
RESTARTED_WORDS = "Signal restarted before it finished."


async def on_state(manager: "SessionManager", event: dict[str, Any], note: str = "") -> None:
    """One `state` event: a helper that ended is closed and reported, and an agent that can
    take messages again gets what its helpers left for it. `note` is added to a failure."""
    session = manager.by_id().get(event["agent"])
    if session is None:
        return
    if _has_ended(session, event["state"]):
        record = session.record
        record.work.outcome = outcome_of(session, note)
        await session.stop()
        manager.save()
        await deliver(manager, session)
    for helper in manager.helpers_of(session.record.id):
        await deliver(manager, helper)


def _has_ended(session: ManagedSession, state: str) -> bool:
    """Whether this event is the end of an open helper (not an older one, overtaken)."""
    record = session.record
    work = record.work
    if record.role is not AgentRole.HELPER or not work.is_open or work.outcome is not None:
        return False
    is_current = record.state.value == state and record.state in _ENDED
    # A switch of models ends turns of its own (the notes), which aren't the job's end.
    return is_current and not work.is_waiting and not session.queued_count and not session.hold


def outcome_of(session: ManagedSession, note: str = "") -> str:
    """The message the parent gets for how this helper stands now.

    Args:
        session: The helper.
        note: A sentence added to a failure.
    """
    record = session.record
    reply = escape_triggers(record.last_texts[-1]) if record.last_texts else ""
    start = f"[Signal helper {record.id}]"
    if record.state is SessionState.IDLE:
        if session.was_interrupted:
            last = f"\nIts last reply:\n{reply}" if reply else ""
            return f"{start} was interrupted before it finished.{last}"
        return f"{start} finished:\n{reply or NO_REPLY_WORDS}"
    why = record.error if record.state is SessionState.ERROR else STOPPED_WORDS
    words = " ".join(part for part in (escape_triggers(why or STOPPED_WORDS), note) if part)
    last = f"\nIts last reply:\n{reply}" if reply else ""
    return f"{start} failed: {words}{last}"


async def deliver(manager: "SessionManager", session: ManagedSession) -> None:
    """Send a helper's waiting outcome to its parent, if the parent can take it now.

    Only between turns: a queued prompt lives in memory, so a stop or a restart would lose it.
    """
    parent = manager.by_id().get(session.record.parent)
    if parent is None or not _can_deliver(manager, session, parent):
        return
    async with one_at_a_time(parent):
        # Again: while a named manager's lock was waited for, it may have been stopped, or its
        # chat started anew, which removes its helpers.
        if _can_deliver(manager, session, parent):
            await _send_outcome(manager, session, parent)


def _can_deliver(
    manager: "SessionManager", session: ManagedSession, parent: ManagedSession
) -> bool:
    """Whether the helper has an outcome to tell and its parent can take it now."""
    record, work, sessions = session.record, session.record.work, manager.by_id()
    if record.role is not AgentRole.HELPER or not work.is_open or work.outcome is None:
        return False
    if sessions.get(record.id) is not session or sessions.get(record.parent) is not parent:
        return False
    is_between_turns = parent.is_live and parent.record.state in _BETWEEN_TURNS
    # During a switch it would only queue; the switch's end tells us again.
    return is_between_turns and parent.hold is None


async def _send_outcome(
    manager: "SessionManager", session: ManagedSession, parent: ManagedSession
) -> None:
    """Send it, once."""
    record, work = session.record, session.record.work
    # A helper's words are marked like any agent's, before they are delivered.
    origin = TextOrigin(None, record.id)
    manager.set_room_mark(parent.record.id, manager.incoming_mark(origin))
    work.is_open = False  # Before the send, so no second event sends it again.
    try:
        await manager.send(parent.record.id, work.outcome)
    except SessionError:
        work.is_open = True
        raise
    work.outcome = None
    manager.save()


def end_interrupted(manager: "SessionManager") -> None:
    """At a daemon start: a helper that was running or waiting never will again."""
    for session in manager.all_sessions():
        record = session.record
        work = record.work
        work.is_waiting = False  # Any role: nothing waits or moves across a restart.
        if record.role is AgentRole.HELPER and work.is_open and work.outcome is None:
            record.state, record.error = SessionState.ERROR, RESTARTED_WORDS
            record.current_task = None
            work.outcome = outcome_of(session)
    manager.save()

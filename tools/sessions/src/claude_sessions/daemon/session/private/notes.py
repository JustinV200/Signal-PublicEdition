"""The voice notes a session sends: a private one's say only that some private job did."""

from signal_hub_notify import HubNote

from claude_sessions.daemon.session.record import SessionRecord
from claude_sessions.notify import (
    approval_needed_note,
    private_approval_note,
    private_failed_note,
    private_finished_note,
    session_failed_note,
    turn_finished_note,
)


def finished_note(record: SessionRecord, final_reply: str) -> HubNote:
    """A turn finished."""
    if record.is_private:
        return private_finished_note()
    return turn_finished_note(record.repo_name, final_reply)


def failed_note(record: SessionRecord, detail: str) -> HubNote:
    """A turn or process failed."""
    if record.is_private:
        return private_failed_note()
    return session_failed_note(record.repo_name, detail)


def approval_note(record: SessionRecord, description: str) -> HubNote:
    """A tool call waits for the owner."""
    if record.is_private:
        return private_approval_note()
    return approval_needed_note(record.repo_name, description)

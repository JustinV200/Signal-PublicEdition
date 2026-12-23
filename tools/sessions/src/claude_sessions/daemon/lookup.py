"""Finding agents among the SessionManager's sessions: main, by ref, live on a transcript, adopted.

Pure functions over the sessions, kept out of manager.py to keep it short.
"""

from collections.abc import Iterable, Mapping

from claude_sessions.daemon.session import AgentRole, ManagedSession, SessionError


def find_main(sessions: Iterable[ManagedSession]) -> ManagedSession | None:
    """The main agent, or None before ensure_main creates it."""
    return next((s for s in sessions if s.record.role is AgentRole.MAIN), None)


def find_by_ref(sessions: Mapping[str, ManagedSession], ref: str) -> ManagedSession | None:
    """A session by managed id, else the newest one with this Claude session id.

    Args:
        sessions: Sessions keyed by managed id.
        ref: A managed id or a Claude session id.
    """
    if ref in sessions:
        return sessions[ref]
    matches = [s for s in sessions.values() if s.record.claude_session_id == ref]
    return max(matches, key=lambda s: s.record.updated_at, default=None)


def find_live_on(
    sessions: Iterable[ManagedSession], claude_session_id: str
) -> ManagedSession | None:
    """A live session running this Claude session id, or None."""
    return next(
        (s for s in sessions if s.is_live and s.record.claude_session_id == claude_session_id),
        None,
    )


def find_readoptable(
    sessions: Mapping[str, ManagedSession], claude_session_id: str
) -> ManagedSession | None:
    """An earlier, stopped adoption of this Claude session, or None when it is new here.

    Args:
        sessions: Sessions keyed by managed id.
        claude_session_id: The live session's current Claude session id.

    Raises:
        SessionError: It is live here already, or it is main's or a manager's session.
    """
    existing = find_by_ref(sessions, claude_session_id)
    if existing is None:
        return None
    if existing.is_live:
        raise SessionError(f"That session is already agent {existing.record.id}.")
    if existing.record.role is not AgentRole.ADOPTED:
        raise SessionError(
            f"That session is agent {existing.record.id}'s; resume or send to it instead."
        )
    return existing

"""order_managers: the order Home lists managers in (plan decision 6).

Pinned managers first, in the order they were pinned; then everyone else by most recent
interaction, newest first. Inactive rows are not moved; they only say so in words.
"""

from claude_sessions.daemon.session import ManagedSession


def order_managers(sessions: list[ManagedSession]) -> list[ManagedSession]:
    """Sort managers for the tree.

    Args:
        sessions: Every non-main session.

    Returns:
        Pinned by pinned_at ascending; then the rest by their latest of last_interaction_at and
        last_message_at (else created_at) descending, ties by created_at descending, then id
        ascending.
    """
    pinned = [s for s in sessions if s.record.pinned_at is not None]
    rest = [s for s in sessions if s.record.pinned_at is None]
    pinned.sort(key=lambda s: (s.record.pinned_at, s.record.id))
    # Two stable passes: id ascending first, then the newer-first keys on top of it.
    rest.sort(key=lambda s: s.record.id)
    rest.sort(
        key=lambda s: (
            _recency(s),
            s.record.created_at,
        ),
        reverse=True,
    )
    return [*pinned, *rest]


def _recency(session: ManagedSession) -> float:
    """The latest of the owner's last interaction and the agent's last visible message."""
    record = session.record
    stamps = [t for t in (record.last_interaction_at, record.last_message_at) if t is not None]
    return max(stamps, default=record.created_at)

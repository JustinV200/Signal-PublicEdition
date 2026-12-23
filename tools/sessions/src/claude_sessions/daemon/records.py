"""The SessionManager's rules for agent records: new ids, the one-main rule, and what may change.

Pure functions over SessionRecord, kept out of manager.py so it stays about
running sessions.
"""

import logging
import uuid
from typing import TYPE_CHECKING, Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.session import AgentRole, SessionError, SessionRecord, SessionState

if TYPE_CHECKING:
    from claude_sessions.daemon.adopt import LiveSession
    from claude_sessions.daemon.session import ManagedSession

logger = logging.getLogger(__name__)

ID_PREFIX = "s-"
ID_HEX_CHARS = 8
# The record fields update_agent may change; the daemon owns the rest.
UPDATABLE_FIELDS = frozenset(
    {"name", "current_task", "progress_pct", "next_step", "needs_owner_at"}
)


def new_record(spec: LaunchSpec, now: float) -> SessionRecord:
    """A fresh manager record in the stopped state (launch() moves it on).

    Args:
        spec: Where it runs (repo name and path come from spec.cwd), its model
            and mode, and its Claude session id (spec.session_id, else spec.resume).
        now: The current time, seconds since the epoch.

    Returns:
        The record; callers set role, name and the rest afterwards.
    """
    return SessionRecord(
        id=f"{ID_PREFIX}{uuid.uuid4().hex[:ID_HEX_CHARS]}",
        repo_name=spec.cwd.name or str(spec.cwd),
        repo_path=str(spec.cwd),
        claude_session_id=spec.session_id or spec.resume or "",
        model=spec.model,
        permission_mode=spec.permission_mode,
        state=SessionState.STOPPED,
        created_at=now,
        updated_at=now,
    )


def demote_extra_mains(records: list[SessionRecord]) -> None:
    """Keep only the newest main among loaded records; the others become managers.

    Only a hand-edited or merged file can hold two, since the daemon never creates a second.

    Args:
        records: Every loaded record; changed in place.
    """
    mains = sorted(
        (record for record in records if record.role is AgentRole.MAIN),
        key=lambda record: record.updated_at,
    )
    for record in mains[:-1]:
        logger.warning("Agents file has more than one main; %s becomes a manager", record.id)
        record.role = AgentRole.MANAGER


def apply_update(record: SessionRecord, changes: dict[str, Any], now: float) -> None:
    """Set the changed fields and stamp the time.

    Args:
        record: The agent's record; changed in place.
        changes: New values for any of UPDATABLE_FIELDS.
        now: The current time, seconds since the epoch.

    Raises:
        SessionError: changes is empty or names another field.
    """
    if not changes or set(changes) - UPDATABLE_FIELDS:
        raise SessionError(f"update_agent changes one or more of {sorted(UPDATABLE_FIELDS)}")
    for field_name, value in changes.items():
        setattr(record, field_name, value)
    record.updated_at = now


def adopted_record(
    spec: LaunchSpec, now: float, live: "LiveSession", main: "ManagedSession | None"
) -> SessionRecord:
    """A new adopted agent's record, under main when main exists."""
    record = new_record(spec, now)
    record.role, record.name = AgentRole.ADOPTED, live.name
    record.parent = main.record.id if main is not None else None
    return record

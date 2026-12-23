"""Builders for agent records and old-format files, for the store and agent tests."""

import json
from pathlib import Path

from claude_sessions.daemon.session import AgentRole, SessionRecord, SessionState


def make_record(
    index: int, state: SessionState = SessionState.STOPPED, role: AgentRole = AgentRole.MANAGER
) -> SessionRecord:
    """A record numbered index (its id, Claude id and times all derive from it)."""
    return SessionRecord(
        id=f"s-{index:08x}",
        repo_name="Demo",
        repo_path="C:/Demo",
        claude_session_id=f"c-{index}",
        model=None,
        permission_mode="default",
        state=state,
        created_at=index,
        updated_at=index,
        role=role,
    )


def write_legacy_sessions(path: Path, records: list[SessionRecord]) -> None:
    """Write records as an old sessions.json: version 1, a "sessions" list, no agent fields."""
    agent_fields = {
        "role",
        "name",
        "parent",
        "worktree",
        "branch",
        "ctx_pct",
        "current_task",
        "compaction_count",
        "last_handoff",
        "progress_pct",
        "next_step",
    }
    entries = [
        {key: value for key, value in record.to_json().items() if key not in agent_fields}
        for record in records
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "sessions": entries}), encoding="utf-8")

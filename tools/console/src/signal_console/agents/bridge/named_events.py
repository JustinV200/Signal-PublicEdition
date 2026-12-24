"""The two events only a named manager has: a tool it called, and the end of its turn.

The daemon marks every line of a named manager's agent `named: true`; other agents' tool
calls never reach the feed. A desktop shell shows these (server/routes/desktop/events.py),
the page ignores them and the phone is sent neither. Neither is kept in the history.
"""

import json
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

MAX_DETAIL_CHARS = 2000
# The input field that best shows what each tool will do. The approval dialog's copy is
# _DETAIL_FIELDS in tools/sessions `claude_sessions/approvals/describe.py`, which the console
# can't import: change both together.
DETAIL_FIELDS = {
    "Bash": "command",
    "PowerShell": "command",
    "Edit": "file_path",
    "MultiEdit": "file_path",
    "Write": "file_path",
    "Read": "file_path",
    "NotebookEdit": "notebook_path",
    "WebFetch": "url",
    "WebSearch": "query",
    "Glob": "pattern",
    "Grep": "pattern",
    "Agent": "description",
    "Task": "description",
}
TURN_END_STATES = frozenset({"idle", "error", "stopped"})


def tool_events(line: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """A `tool` event for a named manager's tool_use line, else nothing."""
    if line.get("named") is not True:
        return []
    detail = _detail(line.get("name"), line.get("input"))
    data = {
        "id": uuid.uuid4().hex,
        "agent": line["agent"],
        "turnId": line.get("turn_id"),
        "tool": line.get("name"),
        "detail": detail[:MAX_DETAIL_CHARS],
        "isCut": len(detail) > MAX_DETAIL_CHARS,
        "at": datetime.now(UTC).isoformat(timespec="milliseconds"),
    }
    return [("tool", data)]


def turn_end_events(line: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """A `turn_end` event when a named manager's state line ends a turn, else nothing."""
    turn_id, state = line.get("turn_id"), line.get("state")
    if line.get("named") is not True or not turn_id or state not in TURN_END_STATES:
        return []
    data = {"id": uuid.uuid4().hex, "agent": line["agent"], "turnId": turn_id, "state": state}
    return [("turn_end", data)]


def _detail(tool: Any, tool_input: Any) -> str:
    """The command, file or address as text; the whole input as JSON for other tools."""
    field = DETAIL_FIELDS.get(tool) if isinstance(tool, str) else None
    if field is not None and isinstance(tool_input, Mapping):
        value = tool_input.get(field)
        if isinstance(value, str):
            return value
    return json.dumps(tool_input, separators=(",", ":"), ensure_ascii=False)

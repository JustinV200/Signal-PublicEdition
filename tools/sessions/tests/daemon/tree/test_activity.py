"""Activity roll-up: which managers read as inactive, and since when."""

from typing import Any

import pytest

from claude_sessions.daemon.tree.activity import activity_of
from claude_sessions.text import format_local_time

NOW = 1_000_000.0
MIN = 60.0


def node(**changes: Any) -> dict[str, Any]:
    """An idle manager with nothing going on; changes override."""
    base = {
        "state": "idle",
        "is_live": True,
        "turn_id": None,
        "queued_count": 0,
        "pending_approval": None,
        "needs_owner_at": None,
        "subagents": [],
        "waits": [],
    }
    return {**base, **changes}


def sub(state: str = "running", age: float = MIN) -> dict[str, Any]:
    return {"state": state, "seen_at": NOW - age}


def wait(due_in: float | None) -> dict[str, Any]:
    return {"next_check_at": None if due_in is None else NOW + due_in}


CASES = {
    "idle": (node(), "inactive"),
    "stopped": (node(state="stopped", is_live=False), "inactive"),
    "working": (node(state="working"), "active"),
    "awaiting_permission": (node(state="awaiting_permission"), "active"),
    "asking": (node(state="asking"), "active"),
    "error": (node(state="error"), "active"),
    "turn_running": (node(turn_id="t-1"), "active"),
    "queued": (node(queued_count=1), "active"),
    "approval_pending": (node(pending_approval={"tool": "Bash"}), "active"),
    "subagent_fresh": (node(subagents=[sub()]), "active"),
    "subagent_manager_not_live": (node(is_live=False, subagents=[sub()]), "inactive"),
    "subagent_stale": (node(subagents=[sub(age=31 * MIN)]), "inactive"),
    "subagent_done": (node(subagents=[sub("done")]), "inactive"),
    "wait_in_5_min": (node(waits=[wait(5 * MIN)]), "active"),
    "wait_in_2_hours": (node(waits=[wait(120 * MIN)]), "inactive"),
    "wait_overdue": (node(waits=[wait(-MIN)]), "active"),
    "wait_event": (node(waits=[wait(None)]), "active"),
    "needs_owner": (node(needs_owner_at="2026-12-01 09:00:00"), "active"),
    "unreadable_node": ({"state": "idle"}, "active"),
}


@pytest.mark.parametrize(("manager", "expected"), CASES.values(), ids=CASES.keys())
def test_activity_rollup(manager: dict[str, Any], expected: str) -> None:
    assert activity_of(manager, NOW - 3600, NOW)["activity"] == expected


def test_idle_since_is_the_later_of_state_change_and_subagent_activity() -> None:
    finished = node(subagents=[sub("done", age=10 * MIN), sub("failed", age=20 * MIN)])

    result = activity_of(finished, NOW - 3600, NOW)

    assert result["idle_since"] == format_local_time(NOW - 10 * MIN)
    assert activity_of(node(state="working"), NOW, NOW)["idle_since"] is None

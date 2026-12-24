"""close_blocker: which managers the daemon may close, and why the others stay open."""

from dataclasses import replace

import pytest

from claude_sessions.daemon.auto_close import CloseFacts, close_blocker

THRESHOLD_S = 2 * 3600.0

# Inactive 2.1 h with a clean, landed worktree and nothing open. Reported progress is not a
# fact: a manager that said 40% but has nothing open is eligible too.
ELIGIBLE = CloseFacts(
    role="manager",
    is_scratch=False,
    is_pinned=False,
    activity="inactive",
    inactive_for_s=2.1 * 3600,
    has_worktree=True,
    is_dirty=False,
    unlanded_commits=0,
    has_pending_approval=False,
    is_asking=False,
    open_waits=0,
    brief_waits=0,
)

CASES = {
    "eligible": ({}, None),
    "no_worktree": ({"has_worktree": False, "is_dirty": None, "unlanded_commits": None}, None),
    "main": ({"role": "main"}, "not a manager"),
    "adopted": ({"role": "adopted"}, "not a manager"),
    "named": ({"is_named": True}, "named"),
    "scratch": ({"is_scratch": True}, "scratch"),
    "pinned": ({"is_pinned": True}, "pinned"),
    "active": ({"activity": "active"}, "active"),
    "activity_unknown": ({"activity": None}, "active"),
    "too_soon": ({"inactive_for_s": 1.9 * 3600}, "inactive for less than the threshold"),
    "approval": ({"has_pending_approval": True}, "needs the owner"),
    "asking": ({"is_asking": True}, "needs the owner"),
    "brief_wait": ({"brief_waits": 1}, "needs the owner"),
    "brief_unreadable": ({"brief_waits": None}, "needs the owner"),
    "open_waits": ({"open_waits": 1}, "open waits"),
    "unlanded": ({"unlanded_commits": 1}, "unlanded work"),
    "dirty": ({"is_dirty": True}, "unlanded work"),
    "git_unreadable": ({"is_dirty": None, "unlanded_commits": None}, "unlanded work"),
}


@pytest.mark.parametrize(("changes", "expected"), CASES.values(), ids=CASES.keys())
def test_close_blocker(changes: dict, expected: str | None) -> None:
    assert close_blocker(replace(ELIGIBLE, **changes), THRESHOLD_S) == expected

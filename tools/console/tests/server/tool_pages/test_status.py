"""The status part: the scheduled task by its own name with when it runs, and the tool's log."""

from pathlib import Path

import pytest

from signal_console.server.tool_pages.frame.registry import ToolFacts
from signal_console.server.tool_pages.frame.status import StatusSnapshot, status_data

LOG = "tools/mail-digest/.state/mail-digest.log"
WHEN = {"kind": "daily", "times": ["07:00"]}
TASK = {
    "tool": "mail-digest",
    "name": "Mail digest",
    "task": "Signal mail digest",
    "trigger": "daily",
    "state": "on",
    "running": False,
    "next_run": None,
    "last_run": None,
    "last_result": None,
    "when": WHEN,
    "protected": None,
    "impact": "No morning mail digest.",
}


@pytest.mark.parametrize("has_log", [True, False])
def test_status_part_names_the_task_and_finds_the_log(tmp_path: Path, has_log: bool) -> None:
    if has_log:
        (tmp_path / LOG).parent.mkdir(parents=True)
        (tmp_path / LOG).write_text("x", encoding="utf-8")
    snapshot = StatusSnapshot([{"id": "mail-digest"}], [TASK], None, "2026-12-15T14:00:00+00:00")
    data = status_data("mail-digest", snapshot, ToolFacts((), (), ()), tmp_path)
    assert data["autostart"] == {
        "state": "on",
        "running": False,
        "next_run": None,
        "last_run": None,
        "last_result": None,
        "when": WHEN,
        "name": "Signal mail digest",
    }
    assert data["log"] == (LOG if has_log else None)

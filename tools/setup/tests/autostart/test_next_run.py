"""`next_run` in `setup autostart`: each backend reads it, and the listing shows it."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from signal_setup import platforms
from signal_setup.autostart.backends import SystemdScheduler
from signal_setup.autostart.backends.windows_tasks import WindowsScheduler, result_words
from signal_setup.autostart.command import list_autostart
from signal_setup.autostart.scheduler import TaskState

NEXT = "2026-12-16T07:00:00-05:00"
LAST = "2026-12-15T07:00:01-05:00"
DESK, DIGEST = "Signal trading-desk daemon", "Signal mail digest"


class FakeScheduler:
    """Only what the listing reads: the task states."""

    def __init__(self, states: dict[str, TaskState]) -> None:
        self._states = states

    def states(self) -> dict[str, TaskState]:
        return self._states

    def command_lines(self) -> list[str]:
        return []


def test_windows_reads_next_run_from_task_scheduler() -> None:
    reply = json.dumps(
        [
            {
                "name": "Signal mail digest",
                "enabled": True,
                "running": False,
                "next": NEXT,
                "last": LAST,
                "result": 1,
            },
            {
                "name": "Signal daemon",
                "enabled": True,
                "running": True,
                "next": None,
                "triggers": {"type": 9},
            },
        ]
    )
    states = WindowsScheduler(lambda _script: reply).states()
    assert states["Signal mail digest"] == TaskState(
        True, False, NEXT, LAST, "failed", {"kind": "other"}
    )
    # Never run: no last time and no result.
    assert states["Signal daemon"] == TaskState(True, True, when={"kind": "logon"})


@pytest.mark.parametrize(
    ("code", "words"),
    [(0, "ok"), (1, "failed"), (0x41306, "failed"), (-2147024894, "failed"),
     (0x41301, None), (0x41325, None), (None, None)],
)  # fmt: skip
def test_result_words(code: int | None, words: str | None) -> None:
    assert result_words(code) == words


def test_systemd_reads_next_run_from_list_timers(tmp_path: Path) -> None:
    (tmp_path / "signal-digest.timer").write_text("", encoding="utf-8")
    (tmp_path / "signal-digest.service").write_text("", encoding="utf-8")
    epoch_us = 1_765_000_000_000_000

    def run(argv: list[str]) -> str:
        if "list-timers" in argv:
            return json.dumps([{"unit": "signal-digest.timer", "next": epoch_us, "last": epoch_us}])
        if "--property=Result" in argv:
            return "success\n"
        return "active\n" if running and "--property=ActiveState" in argv else "enabled\n"

    running = False
    state = SystemdScheduler(run, tmp_path).states()["signal-digest.timer"]
    assert state.next_run and datetime.fromisoformat(state.next_run).timestamp() == 1_765_000_000
    assert state.last_run == state.next_run and state.last_result == "ok"
    # While the service runs, its Result is still the last run's: no result yet.
    running = True
    assert SystemdScheduler(run, tmp_path).states()["signal-digest.timer"].last_result is None


def test_systemd_without_json_list_timers_still_lists_units(tmp_path: Path) -> None:
    (tmp_path / "signal-digest.timer").write_text("", encoding="utf-8")

    def run(argv: list[str]) -> str:
        if "list-timers" in argv:
            raise RuntimeError("unknown option --output=json")
        return "enabled\n"

    assert SystemdScheduler(run, tmp_path).states()["signal-digest.timer"].next_run is None


def test_listing_shows_next_run(tmp_path: Path, capsys, monkeypatch) -> None:
    # Task Scheduler names: on Linux the digest is listed under its systemd unit's name.
    monkeypatch.setattr(platforms, "current", lambda: platforms.WINDOWS)
    digest = TaskState(True, False, NEXT, LAST, "ok")
    scheduler = FakeScheduler({DESK: TaskState(True, True), DIGEST: digest})
    list_autostart(tmp_path, scheduler)
    rows = {row["tool"]: row for row in json.loads(capsys.readouterr().out)}
    assert rows["mail-digest"]["next_run"] == NEXT
    assert rows["mail-digest"]["last_run"] == LAST and rows["mail-digest"]["last_result"] == "ok"
    assert rows["trading-desk"]["next_run"] is None and rows["trading-desk"]["last_run"] is None


def _raise_undecodable(script: str) -> str:
    raise UnicodeDecodeError("cp1252", b"\x81", 0, 1, "x")


@pytest.mark.parametrize(
    ("run", "expected"),
    [
        (lambda script: '"a"', ["a"]),  # PowerShell unrolls a one-item array into a string
        (lambda script: '["a", null, 3]', ["a"]),  # non-strings are dropped
        (lambda script: "", []),
        (_raise_undecodable, []),  # a decode failure reads as "not started by hand"
    ],
)
def test_windows_command_lines_survive_odd_output(run, expected) -> None:
    assert WindowsScheduler(run).command_lines() == expected

"""`setup autostart`: the task list, and turning one tool's task on or off.

A fake Task Scheduler stands in for PowerShell, so no test touches a real task. Only
the PowerShell-side quoting and program lookup run in real PowerShell, read-only.
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from signal_setup import progress, registry
from signal_setup.autostart import (
    AutostartRefused,
    Change,
    Deps,
    command,
    edit,
    list_autostart,
    remove_autostart,
    set_autostart,
    set_when,
)
from signal_setup.autostart import register as register_module
from signal_setup.autostart.backends.windows_tasks import RESOLVE_PROGRAM, quoted, run_powershell
from signal_setup.autostart.scheduler import TaskState

# Task states: enabled or disabled, running now or not.
READY, RUNNING = TaskState(True, False), TaskState(True, True)
DISABLED = TaskState(False, False)
DESK, DIGEST = "Signal trading-desk daemon", "Signal mail digest"


class FakeScheduler:
    """Task states in a dict, and every call that changes one, in order."""

    def __init__(self, states: dict[str, TaskState]) -> None:
        self.tasks, self.calls = dict(states), []
        self.lines: list[str] = []  # the command lines of the running processes

    def states(self) -> dict[str, TaskState]:
        return dict(self.tasks)

    def command_lines(self) -> list[str]:
        return self.lines

    def _set(self, verb: str, name: str, *, enabled: bool, running: bool) -> None:
        self.calls.append(verb)
        self.tasks[name] = TaskState(enabled, running)

    def enable(self, name: str) -> None:
        self._set("enable", name, enabled=True, running=self.tasks[name].running)

    def disable(self, name: str) -> None:
        # Like Task Scheduler: disabling leaves a running process running.
        self._set("disable", name, enabled=False, running=self.tasks[name].running)

    def start(self, name: str) -> None:
        self._set("start", name, enabled=self.tasks[name].enabled, running=True)

    def stop(self, name: str) -> None:
        self._set("stop", name, enabled=self.tasks[name].enabled, running=False)

    def remove(self, name: str) -> None:
        self.calls.append("remove")
        del self.tasks[name]

    def set_daily(self, name: str, times: list[str]) -> None:
        self.calls.append(("set_daily", times))

    def set_interval(self, name: str, minutes: int) -> None:
        self.calls.append(("set_interval", minutes))


@pytest.fixture(autouse=True)
def _on_windows(monkeypatch) -> None:
    """Pin Windows: these tests use Task Scheduler names (the mail digest's included).
    The Linux (systemd) side has its own tests in test_linux_units.py."""
    monkeypatch.setattr(command.platforms, "current", lambda: command.platforms.WINDOWS)


def _set_up(root: Path, tool_id: str) -> None:
    """Record every required step of `tool_id` done, so its missing task can register."""
    data = progress.load(root)
    for step in registry.by_id(tool_id).steps:
        if not step.optional:
            progress.set_step(data, tool_id, step.id, progress.DONE)
    progress.save(root, data)


def _rows(capsys) -> list[dict]:
    return json.loads(capsys.readouterr().out)


def test_list_maps_task_states_and_drops_what_cant_register_here(tmp_path: Path, capsys):
    scheduler = FakeScheduler({DESK: RUNNING, DIGEST: DISABLED})
    for tool_id in ("calendar", "console"):
        _set_up(tmp_path, tool_id)

    assert list_autostart(tmp_path, scheduler) == 0

    rows = {row["tool"]: row for row in _rows(capsys)}
    assert (rows["trading-desk"]["state"], rows["trading-desk"]["running"]) == ("on", True)
    assert (rows["mail-digest"]["state"], rows["mail-digest"]["trigger"]) == ("off", "daily")
    assert rows["calendar"]["state"] == "missing"
    # The console's task is named after the checkout folder and the stored port.
    assert rows["console"]["task"] == f"Signal console ({tmp_path.name}, port 8790)"
    # A tool never set up isn't offered (its task couldn't run), and rcs registers only
    # through its own script, which this checkout lacks.
    assert "whiteboard" not in rows and "rcs" not in rows


@pytest.mark.parametrize(
    ("states", "change", "calls", "registered", "state", "running"),
    [
        # On for a disabled task: enabled, not started.
        ({DIGEST: DISABLED}, Change("mail-digest", True), ["enable"], False, "on", False),
        # On for a missing task: registered through its step, then started on --start.
        ({}, Change("calendar", True, start=True), ["start"], True, "on", True),
        # Off keeps a running daemon running...
        ({DESK: RUNNING}, Change("trading-desk", False), ["disable"], False, "off", True),
        # ...unless --stop is given.
        (
            {DESK: RUNNING},
            Change("trading-desk", False, stop=True),
            ["disable", "stop"],
            False,
            "off",
            False,
        ),
        # --start never starts a second daemon.
        ({DESK: RUNNING}, Change("trading-desk", True, start=True), ["enable"], False, "on", True),
    ],
)
def test_turning_a_task_on_or_off(
    tmp_path: Path, capsys, states, change, calls, registered, state, running
):
    scheduler = FakeScheduler(states)
    _set_up(tmp_path, change.tool)
    asked: list[str] = []

    def register(root: Path, entry) -> bool:
        asked.append(entry.tool)
        scheduler.tasks[entry.task] = READY
        return True

    assert set_autostart(tmp_path, change, Deps(scheduler, register)) == 0

    row = json.loads(capsys.readouterr().out)
    assert scheduler.calls == calls
    assert asked == ([change.tool] if registered else [])
    assert (row["state"], row["running"]) == (state, running)


@pytest.mark.parametrize("is_set_up", [True, False])
def test_a_missing_task_that_cant_register_exits_1(tmp_path: Path, capsys, is_set_up):
    asked: list[str] = []

    def failing_register(root: Path, entry) -> bool:
        asked.append(entry.tool)
        return False

    if is_set_up:
        _set_up(tmp_path, "calendar")

    assert (
        set_autostart(tmp_path, Change("calendar", True), Deps(FakeScheduler({}), failing_register))
        == 1
    )
    # A tool never set up is refused before its register script runs.
    assert asked == (["calendar"] if is_set_up else [])


@pytest.mark.parametrize(
    ("lines", "running"),
    [
        ([r'"C:\py\pythonw.exe" -m signal_scheduler daemon'], True),
        ([r"C:\py\Scripts\scheduler.exe daemon"], True),
        ([r"C:\py\python.exe -m pytest -k scheduler"], False),
        ([], False),
    ],
)
def test_a_daemon_started_by_hand_reads_running(tmp_path: Path, lines, running):
    scheduler = FakeScheduler({"Signal scheduler daemon": READY})
    scheduler.lines = lines
    _set_up(tmp_path, "scheduler")

    row = next(r for r in command.rows(tmp_path, scheduler) if r["tool"] == "scheduler")

    assert row["running"] is running


def test_registering_uses_the_tools_step_without_run_now(tmp_path: Path, monkeypatch):
    seen = {}

    def fake_run_step(root, tool, step, data, asker):
        seen["argv"] = step.argv
        # Something else (the setup window) saves while the script runs.
        meanwhile = progress.load(root)
        meanwhile["answers"]["email"] = "saved meanwhile"
        progress.save(root, meanwhile)
        progress.set_step(data, tool.id, step.id, progress.DONE)
        return progress.DONE

    monkeypatch.setattr(register_module, "run_step", fake_run_step)
    entry = SimpleNamespace(tool="calendar", step="schedule", argv=())

    assert register_module.register_task(tmp_path, entry)
    # The calendar step's own command ends in -RunNow; autostart starts only on --start.
    assert seen["argv"][-1].endswith("register.ps1")
    # Only the step's result lands on the progress: what was saved meanwhile stays.
    saved = progress.load(tmp_path)
    assert saved["answers"]["email"] == "saved meanwhile"
    assert progress.step_status(saved, "calendar", "schedule") == progress.DONE


# PowerShell reads every one of these quotes as a single quote, and -TaskName reads the
# brackets, * and ? as wildcards; a name must reach Task Scheduler exactly as it is.
_ODD_NAME = "it's \u2018a\u2019 \u201a\u201b [x]*?"


@pytest.mark.skipif(sys.platform != "win32", reason="runs Windows PowerShell")
@pytest.mark.parametrize(
    ("script", "expected"),
    [
        # Each character of a quoted name comes back as it was.
        (
            f"([int[]][char[]]{quoted(_ODD_NAME)}) -join ','",
            ",".join(str(ord(c)) for c in _ODD_NAME),
        ),
        # A bare program name (jobhunt's conhost.exe) resolves to the path its process has.
        (RESOLVE_PROGRAM + "Resolve-Program 'conhost.exe'", "conhost.exe"),
    ],
)
def test_powershell_sees_names_and_programs_exactly(script, expected):
    out = run_powershell(script).strip()
    if expected == "conhost.exe":
        assert Path(out).is_absolute() and Path(out).name.lower() == expected
    else:
        assert out == expected


LOGON = {"kind": "logon"}
DAILY_0700 = {"kind": "daily", "times": ["07:00"]}


def test_remove_and_set_when_commands(tmp_path: Path, monkeypatch, capsys):
    _set_up(tmp_path, "console")
    console = command.task_name(tmp_path, command.entry_for("console"))
    scheduler = FakeScheduler(
        {
            console: TaskState(True, True, when=LOGON),
            DIGEST: TaskState(True, False, when=DAILY_0700),
            DESK: TaskState(True, True, when=LOGON),
        }
    )
    # The list rows carry when, protected and impact.
    list_autostart(tmp_path, scheduler)
    rows = {row["tool"]: row for row in _rows(capsys)}
    assert rows["console"]["protected"].startswith("It runs this page")
    assert rows["console"]["impact"] is None
    assert rows["mail-digest"]["when"] == DAILY_0700
    assert rows["mail-digest"]["impact"] == "No morning mail digest."

    # Refused in words, and nothing is called.
    for run, words in [
        (lambda: remove_autostart(tmp_path, "console", scheduler), "can't be removed here"),
        (lambda: remove_autostart(tmp_path, "whiteboard", scheduler), "nothing to remove"),
        (lambda: set_when(tmp_path, "trading-desk", "07:00", scheduler), "no time to change"),
        (lambda: set_when(tmp_path, "whiteboard", "07:00", scheduler), "turn it on first"),
    ]:
        with pytest.raises(AutostartRefused, match=words):
            run()
    assert scheduler.calls == []

    # Off Windows, set edits only the live task (the settings-file route is Windows only).
    monkeypatch.setattr(
        edit, "platforms", SimpleNamespace(current=lambda: "linux", WINDOWS="windows")
    )
    assert set_when(tmp_path, "mail-digest", "06:30", scheduler) == 0
    assert scheduler.calls == [("set_daily", ["06:30"])]
    assert "daily at 06:30" in json.loads(capsys.readouterr().out)["messages"][0]

    assert remove_autostart(tmp_path, "trading-desk", scheduler) == 0
    row = json.loads(capsys.readouterr().out)
    assert scheduler.calls[-1] == "remove" and DESK not in scheduler.tasks
    assert "no decision runs" in row["messages"][0]
    assert "still running" in row["messages"][0]


def test_on_is_refused_while_the_tool_is_switched_off(tmp_path: Path, monkeypatch, capsys):
    from signal_setup.cli import main as cli

    monkeypatch.setattr(cli.autostart, "default_scheduler", lambda: FakeScheduler({}))
    monkeypatch.setattr(cli.active.state, "inactive_tools", lambda root: frozenset({"calendar"}))

    assert (
        cli._autostart(tmp_path, cli.build_parser().parse_args(["autostart", "calendar", "on"]))
        == 1
    )
    assert "switched off (Active)" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("tasks", "code", "words", "fix"),
    [
        ({DIGEST: READY}, 0, "task 'Signal mail digest' is on", None),
        # Set up is not healthy: a failed last run passes the check and rides in `fix`.
        ({DIGEST: TaskState(True, False, None, None, "failed")}, 0, "is on", "last run failed"),
        ({}, 1, "is missing", "setup autostart mail-digest on"),
    ],
)
def test_check_autostart_reads_the_task_and_writes_nothing(
    tmp_path, capsys, tasks, code, words, fix
):
    scheduler = FakeScheduler(tasks)

    assert command.check_autostart(tmp_path, "mail-digest", scheduler) == code

    summary = json.loads(capsys.readouterr().out)
    assert words in summary["words"] and (fix is None or fix in summary["fix"])
    assert scheduler.calls == []

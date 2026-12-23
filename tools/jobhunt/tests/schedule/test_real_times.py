"""The scheduled job's real times on the page: the same, different, unreadable, and no job.
A fake runner stands in for Task Scheduler, so nothing here touches the real task."""

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from jobhunt_tool.cli import commands
from jobhunt_tool.cli.show import show_data
from jobhunt_tool.schedule import task, timer
from jobhunt_tool.settings import DAYS, DEFAULTS

NOW = datetime(2026, 12, 15, 10, 0, tzinfo=timezone(timedelta(hours=-5)))  # a Tuesday
SAME = {at: DAYS for at in ("09:00", "14:00", "20:00")}
EARLY = {at: DAYS for at in ("08:00", "13:00", "19:00")}
WEEKDAYS = DAYS[:5]
SAYS = (
    " This page's settings say every day at 9:00 AM, 2:00 PM and 8:00 PM. "
    "Saving new times or days here changes the real ones."
)


@pytest.mark.parametrize(
    ("state", "slots", "warning", "next_at", "shown"),
    [
        ("on", SAME, None, "2026-12-15T14:00", "on"),
        (
            "on",
            EARLY,
            "Jobs really run every day at 8:00 AM, 1:00 PM and 7:00 PM." + SAYS,
            "2026-12-15T13:00",
            "on",
        ),
        (
            "on",
            {"08:00": WEEKDAYS, "09:30": ("sat",)},
            "Jobs really run weekdays at 8:00 AM; Sat at 9:30 AM." + SAYS,
            "2026-12-16T08:00",
            "on",
        ),
        (
            "off",
            {"08:00": DAYS},
            "The scheduled job is off, but set to run every day at 8:00 AM." + SAYS,
            None,
            "off",
        ),
        ("on", {}, "The scheduled job has no run times." + SAYS, None, "on"),
        ("on", None, "Couldn't read when jobs really run", None, "unknown"),
        ("unknown", None, "Couldn't read when jobs really run", None, "unknown"),
        ("missing", None, None, None, "missing"),
    ],
)
def test_the_page_says_when_the_real_times_differ(state, slots, warning, next_at, shown):
    data = show_data(DEFAULTS, ([], 0), None, NOW, (state, slots))
    warnings = data["words"]["warnings"]
    assert len(warnings) == (warning is not None)
    assert warning is None or warnings[0].startswith(warning)
    assert (data["next_run"] or "")[:16] == (next_at or "")
    assert data["task"] == shown


def test_settings_that_cant_be_read_are_called_the_defaults():
    data = show_data(DEFAULTS, ([], 0), "config.toml can't be read", NOW, ("on", EARLY))
    assert "The built-in defaults say every day at 9:00 AM" in data["words"]["warnings"][0]


def test_a_pause_still_means_no_next_run():
    paused = replace(DEFAULTS, pause=replace(DEFAULTS.pause, paused=True))
    assert show_data(paused, ([], 0), None, NOW, ("on", EARLY))["next_run"] is None


def _trigger(**fields):
    plain = {"at": "09:00", "kind": task._DAILY, "days": 0, "every": 1, "on": True, "extra": ""}
    return plain | fields


@pytest.mark.parametrize(
    ("code", "triggers", "expected"),
    [
        (0, [_trigger(), _trigger(at="08:00")], {"08:00": DAYS, "09:00": DAYS}),
        # Sunday is bit 1, Monday 2; two triggers at one time add up.
        (
            0,
            [_trigger(kind=task._WEEKLY, days=3), _trigger(kind=task._WEEKLY, days=64)],
            {"09:00": ("mon", "sat", "sun")},
        ),
        (0, [_trigger(on=False)], {}),
        (0, [_trigger(every=2)], None),
        (0, [_trigger(extra="PT1H")], None),
        (0, [_trigger(kind="MSFT_TaskLogonTrigger")], None),
        (0, [{"at": "09:00"}], None),
        (0, None, None),  # no task
        (1, [_trigger()], None),  # the read failed
    ],
)
def test_the_windows_task_is_read_with_its_days(code, triggers, expected):
    calls = []

    def run(argv, _timeout):
        calls.append(argv[-1])
        return code, json.dumps(triggers), ""

    assert task.read_task_slots(run) == expected
    assert [("Get-ScheduledTask" in c, "Set-" in c) for c in calls] == [(True, False)]


def test_the_linux_timer_is_read_with_its_days():
    path = timer.UNIT_DIR / timer.TIMER
    path.write_text("[Timer]\nOnCalendar=Mon,Wed *-*-* 08:00:00\nOnCalendar=*-*-* 14:00:00\n")
    assert timer.read_task_slots() == {"08:00": ("mon", "wed"), "14:00": DAYS}
    path.write_text("[Timer]\nOnCalendar=hourly\n")
    assert timer.read_task_slots() is None


def test_show_reads_the_job_and_not_the_settings(tmp_paths, monkeypatch, capsys):
    monkeypatch.setattr(commands, "read_task_state", lambda: "on")
    monkeypatch.setattr(commands, "read_task_slots", lambda: EARLY)
    assert commands.show_command(None) == 0
    assert "Jobs really run" in json.loads(capsys.readouterr().out)["words"]["warnings"][0]

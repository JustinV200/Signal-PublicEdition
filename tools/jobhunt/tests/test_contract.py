"""Tests for the schedules contract: the rows and the actions. A fake runner stands in for Task
Scheduler, so nothing here touches the real task."""

import json
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from jobhunt_tool import paths
from jobhunt_tool.contract import rows, run_action, schedules_json
from jobhunt_tool.errors import Refused
from jobhunt_tool.schedule import backend, read_task_times, task
from jobhunt_tool.settings import DEFAULTS, load_settings, save_settings

TZ = timezone(timedelta(hours=-5))
NOW = datetime(2026, 12, 15, 10, 0, tzinfo=TZ)
ALL_DAYS = list(DEFAULTS.schedule.days)


@pytest.fixture(autouse=True)
def windows_scheduler(monkeypatch):
    """These rows and actions are checked against Task Scheduler (timer.py has its own tests)."""
    monkeypatch.setattr(backend, "_backend", task)
    monkeypatch.setattr(rows, "SCHEDULER_NAME", "Task Scheduler")


class FakeRunner:
    """Records each call. `state` answers the state read; `apply` is the install script's reply."""

    def __init__(self, state="Ready", apply=(0, "", "")):
        self.state, self.apply, self.calls, self.plans = state, apply, [], []

    def __call__(self, argv, timeout_s):
        self.calls.append(argv)
        if "-PlanFile" in argv:
            path = argv[argv.index("-PlanFile") + 1]
            with open(path, encoding="utf-8") as handle:
                self.plans.append(json.load(handle))
            return self.apply
        return 0, self.state + "\n", ""


def _settings(**schedule):
    return replace(DEFAULTS, schedule=replace(DEFAULTS.schedule, **schedule))


PAUSED = replace(DEFAULTS, pause=replace(DEFAULTS.pause, paused=True))
ONE_TIME = _settings(times=("09:00",))
ONLY = "it's the only run time; change it or pause the runs instead"
RUN_WORDS = {
    "missing": "no scheduled task: register it with Run setup again",
    "off": "the task is off: turn it on in Settings > Tools",
    "unknown": "the scheduled task couldn't be read",
}


def _facts(settings, state):
    """Per row: id, when, can_remove, has next_run, paused, why_not run and remove, option names."""
    doc = schedules_json(settings, state, NOW)
    assert doc["version"] == 2
    return [
        (
            r["id"],
            r["when"]["value"],
            r["can_remove"],
            r["next_run"] is not None,
            r["paused"],
            r["why_not"]["run"],
            r["why_not"]["remove"],
            [o["name"] for o in r["options"]],
        )
        for r in doc["schedules"]
    ]


THREE = [
    (f"at-{t}", f"{t[:2]}:00", True, True, False, None, None, []) for t in ("0900", "1400", "2000")
]
LAST = ("at-0900", "09:00", False, True, False, None, ONLY, [])
EVERY_WHY = (
    "every-N-hours runs can't be removed one at a time; pause them, "
    "or switch to set times on the Job hunt page"
)


@pytest.mark.parametrize(
    ("settings", "state", "expected"),
    [
        (DEFAULTS, "on", THREE),
        (ONE_TIME, "on", [LAST]),
        *[
            (ONE_TIME, state, [(*LAST[:3], False, False, words, ONLY, [])])
            for state, words in RUN_WORDS.items()
        ],
        (
            _settings(mode="every"),
            "on",
            [("every", "09:00", False, True, False, None, EVERY_WHY, ["every-hours"])],
        ),
        (PAUSED, "on", [(*row[:3], False, True, *row[5:]) for row in THREE]),
    ],
)
def test_schedules_rows(settings, state, expected):
    assert _facts(settings, state) == expected


def _plan(times):
    return {"times": times, "days": ALL_DAYS, "daily": True}


NEW_TIMES = ["10:30", "14:00", "20:00"]
# Each case: args, start settings, runner, expected outcome (0, or words in the refusal), saved
# times, saved paused flag, the plans sent to the task, and what the last runner call holds
# (None: no runner call at all).
ACTION_CASES = {
    "set": (("set", "at-0900", "10:30", {}), DEFAULTS, FakeRunner(), 0, NEW_TIMES, False, [_plan(NEW_TIMES)], "-TriggersOnly"),
    # Same time again still re-sets the task: it may have drifted (changed outside Signal).
    "set-same": (("set", "at-0900", "09:00", {}), DEFAULTS, FakeRunner(), 0, ["09:00", "14:00", "20:00"], False, [_plan(["09:00", "14:00", "20:00"])], "-TriggersOnly"),
    "set-dup": (("set", "at-0900", "14:00", {}), DEFAULTS, FakeRunner(), "already a run", None, False, [], None),
    "set-unknown": (("set", "at-9999", "10:00", {}), DEFAULTS, FakeRunner(), "no schedule 'at-9999'", None, False, [], None),
    "set-apply-fails": (("set", "at-0900", "10:30", {}), DEFAULTS, FakeRunner(apply=(1, "", "Access denied")), "Access denied", None, False, [_plan(NEW_TIMES)], "-TriggersOnly"),
    "remove-last": (("remove", "at-0900", None, {}), ONE_TIME, FakeRunner(), "only run time", None, False, [], None),
    "remove-no-task": (("remove", "at-1400", None, {}), DEFAULTS, FakeRunner(apply=(3, "no task", "")), 0, ["09:00", "20:00"], False, [_plan(["09:00", "20:00"])], "-TriggersOnly"),
    "pause": (("pause", "at-0900", None, {}), DEFAULTS, FakeRunner(), 0, None, True, [], None),
    "run-off": (("run", "at-0900", None, {}), DEFAULTS, FakeRunner("Disabled"), RUN_WORDS["off"], None, False, [], "Get-ScheduledTask"),
    "run": (("run", "at-0900", None, {}), DEFAULTS, FakeRunner("Ready"), 0, None, False, [], "Start-ScheduledTask"),
}  # fmt: skip


@pytest.mark.parametrize("case", ACTION_CASES)
def test_schedule_actions(tmp_paths, case):
    args, start, runner, outcome, times, paused, plans, last_call = ACTION_CASES[case]
    save_settings(start, paths.CONFIG_PATH)
    try:
        got = run_action(*args, runner=runner)
    except Refused as err:
        got = str(err)
    assert got == 0 if outcome == 0 else outcome in got
    saved = load_settings(paths.CONFIG_PATH)
    # A refusal, or a task change that failed, leaves config.toml as it was.
    expected_times = tuple(times) if times and outcome == 0 else start.schedule.times
    assert (saved.schedule.times, saved.pause.paused) == (expected_times, paused)
    assert runner.plans == plans
    if last_call is None:
        assert runner.calls == []
    else:
        assert last_call in " ".join(runner.calls[-1])


def test_resume_clears_until_without_a_task_call(tmp_paths):
    # A paused-until date and the flag both go on Resume.
    waiting = replace(PAUSED, pause=replace(PAUSED.pause, until=date(2099, 1, 1)))
    save_settings(waiting, paths.CONFIG_PATH)
    runner = FakeRunner()
    run_action("resume", "at-0900", None, {}, runner=runner)
    resumed = load_settings(paths.CONFIG_PATH).pause
    assert (resumed.paused, resumed.until, runner.calls) == (False, None, [])


@pytest.mark.parametrize(
    ("task_times", "expected"),
    [
        (["09:00", "14:00", "20:00"], None),  # the same times
        (None, None),  # unknown: no claim
        (
            ["08:00", "14:00", "20:00"],
            "Task Scheduler runs it at 08:00, 14:00, 20:00; "
            "Job hunt's settings say 09:00, 14:00, 20:00",
        ),
        ([], "Task Scheduler runs it at no times;"),
    ],
)
def test_changed_outside(task_times, expected):
    rows = schedules_json(DEFAULTS, "on", NOW, task_times)["schedules"]
    assert {r["changed_outside"] is None for r in rows} == {expected is None}
    if expected:
        assert rows[0]["changed_outside"].startswith(expected)


@pytest.mark.parametrize(
    ("code", "out", "expected"),
    [
        (0, '["14:00","09:00","09:00"]', ["09:00", "14:00"]),
        (0, "null", None),  # no task
        (1, '["09:00"]', None),  # the read failed
        (0, "not json", None),
    ],
)
def test_read_task_times(code, out, expected):
    assert read_task_times(lambda argv, timeout_s: (code, out, "")) == expected

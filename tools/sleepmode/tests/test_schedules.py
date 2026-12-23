"""Tests for `sleepmode schedules`: the contract's shape and the refused actions."""

import dataclasses
import json
from datetime import datetime

import pytest

from sleepmode.control import SleepState, WakeEditError
from sleepmode.schedules import (
    PAUSE_REFUSED,
    TIMER_NAME,
    UNKNOWN_TASK,
    ScheduleActions,
    ScheduleRequest,
    run_schedules,
)

ROW_KEYS = {
    "id", "name", "next_run", "last_run", "last_result", "last_detail",
    "paused", "can_pause", "can_run_now",
    "words", "can_remove", "can_edit", "when", "options", "why_not", "changed_outside",
}  # fmt: skip
PENDING = SleepState(
    is_asleep=True,
    wake_at=datetime(2026, 12, 16, 7, 0),
    woke_at=datetime(2026, 12, 15, 7, 0),
    woke_by="schedule",
)


def _refusing(words: str):
    def refuse(*_args) -> SleepState:
        raise WakeEditError(words)

    return refuse


def _actions(**changes) -> ScheduleActions:
    def never(*_args) -> SleepState:
        raise AssertionError("called an action that shouldn't run")

    fields = {"read_state": lambda: PENDING, "wake": never, "move_wake": never, "drop_wake": never}
    return ScheduleActions(**{**fields, **changes})


@pytest.mark.parametrize(
    ("state", "rows"),
    [(PENDING, 1), (SleepState(is_asleep=True), 0), (SleepState(is_asleep=False), 0), (None, 0)],
)
def test_lists_the_pending_wake_task_only(state, rows, capsys) -> None:
    assert run_schedules(ScheduleRequest(None, None), _actions(read_state=lambda: state)) == 0
    answer = json.loads(capsys.readouterr().out)
    assert answer["version"] == 2 and len(answer["schedules"]) == rows
    if rows:
        row = answer["schedules"][0]
        assert set(row) == ROW_KEYS
        next_run = datetime.fromisoformat(row["next_run"])
        assert next_run.utcoffset() is not None and next_run.replace(tzinfo=None) == PENDING.wake_at
        assert row["last_result"] == "ok"
        assert row["when"] == {"kind": "datetime", "value": "2026-12-16T07:00", "tz": None}
        assert (row["can_pause"], row["can_run_now"]) == (False, True)
        assert row["why_not"]["pause"] == PAUSE_REFUSED


def test_a_wake_by_input_is_not_reported_ok(capsys) -> None:
    state = dataclasses.replace(PENDING, woke_by="input")
    run_schedules(ScheduleRequest(None, None), _actions(read_state=lambda: state))
    row = json.loads(capsys.readouterr().out)["schedules"][0]
    assert row["last_result"] is None and row["last_detail"] == "woke by input"


@pytest.mark.parametrize(
    ("request_", "actions", "code", "out", "err"),
    [
        (ScheduleRequest("pause", "wake"), _actions(), 1, "", PAUSE_REFUSED),
        (ScheduleRequest("resume", "wake"), _actions(), 1, "", PAUSE_REFUSED),
        (ScheduleRequest("remove", "nope"), _actions(), 1, "", "no schedule 'nope'"),
        (
            ScheduleRequest("run", "wake"),
            _actions(wake=lambda: PENDING),
            0,
            "Sleep mode is off",
            "",
        ),
        (
            ScheduleRequest("set", "wake", "07:30"),
            _actions(move_wake=lambda when: PENDING),
            0,
            "Wake moved to Wed 16 Dec 07:00.",
            "",
        ),
        (
            ScheduleRequest("remove", "wake"),
            _actions(drop_wake=lambda: PENDING),
            0,
            "Wake removed",
            "",
        ),
        (
            ScheduleRequest("remove", "wake"),
            _actions(drop_wake=_refusing("no schedule 'wake': no wake time is set")),
            1,
            "",
            "sleepmode: no schedule 'wake': no wake time is set",
        ),
    ],
)
def test_actions(request_, actions, code, out, err, capsys) -> None:
    assert run_schedules(request_, actions) == code
    captured = capsys.readouterr()
    assert out in captured.out and err in captured.err


@pytest.mark.parametrize(
    ("task_time", "expect"),
    [
        (datetime(2026, 12, 16, 7, 0, 30), None),  # same minute
        (datetime(2026, 12, 16, 7, 30), "set for Wed 07:30; sleep mode will wake at 07:00"),
        (None, f"missing from {TIMER_NAME}"),
        (UNKNOWN_TASK, None),  # schtasks couldn't say: no claim
    ],
)
def test_changed_outside(task_time, expect, capsys) -> None:
    actions = _actions(read_task_time=lambda: task_time)
    run_schedules(ScheduleRequest(None, None), actions)
    row = json.loads(capsys.readouterr().out)["schedules"][0]
    if expect is None:
        assert row["changed_outside"] is None
    else:
        assert expect in row["changed_outside"]

"""Tests for moving and removing the pending wake while asleep (on fakes, no real tasks)."""

import dataclasses
import subprocess
from datetime import datetime

import pytest
from support.fakes import make_rig

from sleepmode.control import WakeEditError, drop_wake, load_state, move_wake
from sleepmode.schedule import ScheduleError

TASK_FAILURES = [ScheduleError("denied"), subprocess.TimeoutExpired("schtasks", 30)]


def _asleep_rig(tmp_path, wake: str | None = "07:00"):
    rig = make_rig(tmp_path)
    rig.sleep_mode.sleep(wake_at=wake)
    return rig, load_state(rig.state_path)


def _untouched_screens(rig) -> bool:
    return not (rig.screens.powered_on or rig.whiteboard.hides or rig.lighting.restores)


@pytest.mark.parametrize("wake", ["07:00", None])
def test_move_wake_keeps_the_sleep_going(tmp_path, wake) -> None:
    rig, before = _asleep_rig(tmp_path, wake)

    moved = move_wake(rig.deps, "2026-10-21T07:30")

    expected = datetime(2026, 10, 21, 7, 30)
    assert rig.scheduler.pending == expected and moved.wake_at == expected
    assert load_state(rig.state_path) == dataclasses.replace(before, wake_at=expected)
    assert _untouched_screens(rig) and rig.keeper.stopped == []


def test_move_wake_refuses_when_awake(tmp_path) -> None:
    rig = make_rig(tmp_path)  # never slept
    with pytest.raises(WakeEditError, match="sleep mode is off"):
        move_wake(rig.deps, "07:00")
    assert rig.scheduler.scheduled == []


@pytest.mark.parametrize("when", ["2026-10-01T07:00", "soon"])
def test_move_wake_refuses_a_bad_or_past_time(tmp_path, when) -> None:
    rig, before = _asleep_rig(tmp_path)
    calls = len(rig.scheduler.scheduled)
    with pytest.raises(ValueError):
        move_wake(rig.deps, when)
    assert len(rig.scheduler.scheduled) == calls and load_state(rig.state_path) == before


@pytest.mark.parametrize("failure", TASK_FAILURES)
@pytest.mark.parametrize(
    ("edit", "new_time"),
    [(lambda deps: move_wake(deps, "08:00"), datetime(2026, 10, 20, 8, 0)), (drop_wake, None)],
    ids=["move", "drop"],
)
def test_a_failed_timer_keeps_the_new_time_and_says_so(tmp_path, failure, edit, new_time) -> None:
    rig, before = _asleep_rig(tmp_path)
    rig.scheduler.error = failure
    with pytest.raises(WakeEditError, match="the wake time is changed, but its wake task"):
        edit(rig.deps)
    assert load_state(rig.state_path) == dataclasses.replace(before, wake_at=new_time)


@pytest.mark.parametrize(
    "edit", [lambda deps: move_wake(deps, "08:00"), drop_wake], ids=["move", "drop"]
)
def test_a_failed_save_leaves_the_state_and_the_timer(tmp_path, edit, monkeypatch) -> None:
    rig, before = _asleep_rig(tmp_path)

    def fail_to_save(*_args) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr("sleepmode.control.wake_edit.save_state", fail_to_save)
    with pytest.raises(WakeEditError, match="couldn't save the sleep state: .*nothing changed"):
        edit(rig.deps)
    assert load_state(rig.state_path) == before and rig.scheduler.pending == before.wake_at


def test_drop_wake_leaves_sleep_mode_on(tmp_path) -> None:
    rig, before = _asleep_rig(tmp_path)

    dropped = drop_wake(rig.deps)

    assert rig.scheduler.pending is None
    assert dropped.is_asleep and dropped.wake_at is None
    assert load_state(rig.state_path) == dataclasses.replace(before, wake_at=None)
    assert _untouched_screens(rig)
    with pytest.raises(WakeEditError, match="no wake time is set"):
        drop_wake(rig.deps)

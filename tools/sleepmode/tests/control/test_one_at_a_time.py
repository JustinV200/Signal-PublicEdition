"""Fixed cases for commands that overlap, die or fail part-way (test_overlap finds them)."""

import dataclasses
import threading
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timedelta

import pytest
from support.fakes import KEEPER_PID, MAIN, NOW, PROJECTOR, SIDE, make_rig

import sleepmode.control.machine as machine
import sleepmode.control.state as state_module
import sleepmode.control.wake as wake_module
import sleepmode.control.wake_lighting as wake_lighting_module
from sleepmode import wiring
from sleepmode.control import (
    SleepModeError,
    WakeEditError,
    drop_wake,
    load_state,
    move_wake,
)
from sleepmode.control.lock import BUSY, UNUSABLE
from sleepmode.keeper import KEEP, WAKE_ON_TIME, decide
from sleepmode.lighting import LightingReport

PENDING = datetime(2026, 10, 20, 7, 0)
ALARM = timedelta(seconds=30)


class _Killed(BaseException):
    """Stands in for a kill: nothing after the raise is looked at."""


def _set(rig, name: str, value: object) -> None:
    object.__setattr__(rig.deps, name, value)  # SleepDeps is frozen


def _killed(rig, target: object, name: str) -> None:
    """Make `target.name` kill the command: its rollback dies at its first call too."""

    def die_again() -> None:
        raise _Killed

    def die(*_args: object, **_kwargs: object) -> None:
        _set(rig, "list_monitors", die_again)
        raise _Killed

    object.__setattr__(target, name, die)


def _wake_beside(rig) -> None:
    """A wake that can't use the lock file, run while something else holds the lock."""
    real_lock = rig.deps.lock

    @contextmanager
    def unusable(timeout_s, give_up):
        yield UNUSABLE

    _set(rig, "lock", unusable)
    try:
        rig.sleep_mode.wake()
    finally:
        _set(rig, "lock", real_lock)


def _in_thread(call: Callable[[], object]) -> tuple[threading.Thread, list[object]]:
    result: list[object] = []
    thread = threading.Thread(target=lambda: result.append(call()), daemon=True)
    thread.start()
    thread.join(timeout=0.4)  # long enough to reach the lock
    return thread, result


def _ring(rig, now: datetime, monkeypatch) -> str:
    """What the keeper of the saved sleep decides at `now`."""
    monkeypatch.setattr(wiring, "STATE_FILE", rig.state_path)
    reading = wiring.read_state_for_keeper()
    return decide(reading, reading.session_id, False, now)


def _rig(tmp_path, **kwargs):
    rig = make_rig(tmp_path, **kwargs)
    rig.screens.ddc_devices.update({MAIN.device_name, SIDE.device_name})
    return rig


def test_a_wake_without_the_lock_landing_at_sleeps_last_save(tmp_path, monkeypatch) -> None:
    rig = _rig(tmp_path)
    save = machine.save_state

    def wake_then_save(path, state) -> None:
        # The claim names the projector alone: this is the final save, past its check.
        if len(state.monitors) > 1:
            monkeypatch.setattr(machine, "save_state", save)
            _wake_beside(rig)
        save(path, state)

    monkeypatch.setattr(machine, "save_state", wake_then_save)
    rig.sleep_mode.sleep()

    assert not rig.screens.dark
    rig.sleep_mode.sleep()
    assert rig.sleep_mode.status().is_keeper_running and len(rig.keeper.started) == 2


@pytest.mark.parametrize("by", ["wake", "rollback"])
def test_a_wake_that_cannot_be_saved_leaves_it_interrupted_and_lit(
    tmp_path, monkeypatch, by
) -> None:
    rig = _rig(tmp_path)
    saves = [(m, m.save_state) for m in (wake_module, wake_lighting_module)]

    def refuse_awake(save):
        def refusing(path, state) -> None:
            if not state.is_asleep:
                raise OSError("the disk is full")
            save(path, state)

        return refusing

    for module, save in saves:
        monkeypatch.setattr(module, "save_state", refuse_awake(save))
    if by == "wake":
        rig.sleep_mode.sleep(wake_at="07:00")
        rig.sleep_mode.wake()
    else:

        def broken(seed: int) -> None:
            raise RuntimeError("after the main display went dark")

        rig.whiteboard.show = broken
        with pytest.raises(SleepModeError):
            rig.sleep_mode.sleep(wake_at="07:00")

    assert not rig.screens.dark and not rig.sleep_mode.status().is_keeper_running
    assert rig.keeper.stopped == [(KEEPER_PID, 1)]
    for module, save in saves:
        monkeypatch.setattr(module, "save_state", save)
    assert not rig.sleep_mode.wake().is_asleep
    assert rig.scheduler.pending is None and rig.lighting.restores >= 1


@pytest.mark.parametrize(
    ("edit", "timer_call", "new_time"),
    [
        (lambda deps: move_wake(deps, "08:00"), "schedule", datetime(2026, 10, 20, 8, 0)),
        (drop_wake, "cancel", None),
    ],
    ids=["move", "drop"],
)
def test_an_edit_killed_before_the_timer_leaves_the_keeper_the_new_time(
    tmp_path, monkeypatch, edit, timer_call, new_time
) -> None:
    rig = _rig(tmp_path)
    rig.sleep_mode.sleep(wake_at="07:00")
    _killed(rig, rig.scheduler, timer_call)

    with pytest.raises(_Killed):
        edit(rig.deps)

    assert load_state(rig.state_path).wake_at == new_time
    assert _ring(rig, PENDING + ALARM, monkeypatch) == KEEP
    if new_time is not None:
        assert _ring(rig, new_time + ALARM, monkeypatch) == WAKE_ON_TIME


class _Lamp:
    """Lights with no `day` profile: off snapshots them, then turns them black."""

    def __init__(self) -> None:
        self.look, self.snapshot, self.offs = "day", None, []
        self.die_after: str | None = None

    def off(self, may_snapshot: bool) -> LightingReport:
        self.offs.append(may_snapshot)
        if may_snapshot or self.snapshot is None:
            self.snapshot = self.look
        self._reached("snapshot")
        self.look = "black"
        self._reached("black")
        return LightingReport(("off",))

    def restore(self) -> LightingReport:
        self.look = self.snapshot or self.look
        return LightingReport(("back",))

    def _reached(self, stage: str) -> None:
        if self.die_after == stage:
            self.die_after = None
            raise _Killed


@pytest.mark.parametrize("next_command", ["wake", "sleep"])
@pytest.mark.parametrize("stage", ["snapshot", "black"])
def test_a_sleep_killed_in_the_lights_step_gets_them_back(tmp_path, stage, next_command) -> None:
    lamp = _Lamp()
    rig = _rig(tmp_path, lighting=lamp)
    listing = rig.deps.list_monitors
    lamp.die_after = stage

    def die_in_rollback() -> None:
        raise _Killed

    def arm(may_snapshot: bool, off=lamp.off) -> LightingReport:
        _set(rig, "list_monitors", die_in_rollback)
        return off(may_snapshot)

    lamp.off = arm
    with pytest.raises(_Killed):
        rig.sleep_mode.sleep()
    _set(rig, "list_monitors", listing)
    del lamp.off

    if next_command == "sleep":
        rig.sleep_mode.sleep()
        assert lamp.offs == [True, False]
    rig.sleep_mode.wake()
    assert lamp.look == "day"


@pytest.mark.parametrize("sleeps_at", ["hide", "restore"])
@pytest.mark.parametrize("outcome", [UNUSABLE, BUSY])
def test_a_wake_without_the_lock_leaves_the_lights_owed(tmp_path, outcome, sleeps_at) -> None:
    # Regression (seed 4171): it saved "nothing owed" over a sleep that had since turned
    # the lights off and died, and no later wake restored them.
    lamp = _Lamp()
    rig = _rig(tmp_path, lighting=lamp)
    rig.sleep_mode.sleep()
    if sleeps_at == "hide":
        rig.sleep_mode.wake()  # so the wake without the lock reads "nothing owed"
    real_lock, listing = rig.deps.lock, rig.deps.list_monitors
    hide, restore = rig.whiteboard.hide, lamp.restore

    def die_again() -> None:
        raise _Killed

    def killed_sleep() -> None:
        rig.whiteboard.hide, lamp.restore = hide, restore
        _set(rig, "lock", real_lock)

        def off_then_die(may_snapshot: bool, off=lamp.off) -> LightingReport:
            _set(rig, "list_monitors", die_again)  # the rollback dies too
            return off(may_snapshot)

        lamp.off, lamp.die_after = off_then_die, "black"
        with pytest.raises(_Killed):
            rig.sleep_mode.sleep()
        del lamp.off
        _set(rig, "list_monitors", listing)

    def sleep_at_restore() -> LightingReport:
        report = restore()
        killed_sleep()
        return report

    if sleeps_at == "hide":
        rig.whiteboard.hide = lambda: (killed_sleep(), hide())
    else:
        lamp.restore = sleep_at_restore

    @contextmanager
    def no_lock(timeout_s, give_up):
        yield outcome

    _set(rig, "lock", no_lock)
    assert rig.sleep_mode.wake().lights_off
    _set(rig, "lock", real_lock)

    saved = load_state(rig.state_path)
    assert saved.lights_off and not any(result.is_projector for result in saved.monitors)
    rig.sleep_mode.sleep()
    assert lamp.offs[-1] is False  # black is never saved as the "before" look
    assert not rig.sleep_mode.wake().lights_off and lamp.look == "day"


def test_a_projector_that_drops_off_again_needs_its_button_then_a_wake(tmp_path) -> None:
    # A limit: it was off the list at the fresh sleep, so no projector was recorded, and
    # the second sleep turned it off like any monitor.
    rig = _rig(tmp_path, monitors=(MAIN, SIDE))
    rig.screens.ddc_devices.add(PROJECTOR.device_name)
    rig.sleep_mode.sleep()
    rig.monitors.insert(1, PROJECTOR)
    rig.sleep_mode.sleep()
    rig.monitors.remove(PROJECTOR)

    awake = rig.sleep_mode.wake()
    assert rig.screens.dark == {PROJECTOR.device_name}
    assert any("PROJ-1" in note and "press its power button" in note for note in awake.notes)
    rig.monitors.insert(1, PROJECTOR)
    rig.sleep_mode.wake()
    assert not rig.screens.dark


def test_displays_renumbered_by_a_restart_get_the_projector_picked_again(tmp_path) -> None:
    rig = _rig(tmp_path)
    rig.sleep_mode.sleep()
    rig.keeper.stop(KEEPER_PID, 1)  # the restart: interrupted, and the two names swap
    rig.monitors[:] = [
        dataclasses.replace(MAIN, device_name=PROJECTOR.device_name),
        dataclasses.replace(PROJECTOR, device_name=MAIN.device_name),
    ]
    state = rig.sleep_mode.sleep()
    picked = [(m.friendly_name, m.device_name) for m in state.monitors if m.is_projector]
    assert picked == [(PROJECTOR.friendly_name, MAIN.device_name)]


@pytest.mark.parametrize("then", ["wake, projector gone", "wake, projector back", "while dark"])
def test_a_projector_that_drops_off_the_list_leaves_no_monitor_off(tmp_path, then) -> None:
    # Regression: the pick fell on a monitor that was off, and every wake then skipped it.
    rig = _rig(tmp_path, monitors=(MAIN, PROJECTOR, SIDE))
    if then == "while dark":
        lit: list[set[str]] = []
        waiting: list[threading.Thread] = []

        def lose_it_then_wake() -> None:
            rig.monitors.remove(PROJECTOR)
            rig.screens.dark.add(SIDE.device_name)  # as if it were already off
            waiting.append(_in_thread(rig.sleep_mode.wake)[0])
            lit.append(set(rig.screens.dark))

        rig.screens.during_power_off = lose_it_then_wake
        rig.sleep_mode.sleep()
        waiting[0].join(timeout=20)
        assert lit == [set()]
    else:
        rig.sleep_mode.sleep()
        rig.monitors.remove(PROJECTOR)
        rig.sleep_mode.sleep()
        if then == "wake, projector back":
            rig.monitors.insert(1, PROJECTOR)
        rig.screens.powered_on.clear()
        rig.sleep_mode.wake()
        assert SIDE.device_name in rig.screens.powered_on
    assert not rig.screens.dark and PROJECTOR.device_name not in rig.screens.powered_on


def test_a_wake_without_the_lock_while_the_keeper_starts_fails_the_sleep(tmp_path) -> None:
    rig = _rig(tmp_path)
    rig.keeper.lingers = True  # takes 10 s to leave: still alive when sleep looks
    start = rig.deps.start_keeper

    def wake_meanwhile(options):
        keeper = start(options)
        _wake_beside(rig)
        return keeper

    _set(rig, "start_keeper", wake_meanwhile)
    with pytest.raises(SleepModeError, match="a wake arrived"):
        rig.sleep_mode.sleep()
    assert not rig.screens.dark and not load_state(rig.state_path).is_asleep


def test_a_re_sleep_just_after_the_wake_time_keeps_it_for_the_alarm(tmp_path, monkeypatch) -> None:
    rig = _rig(tmp_path)
    rig.sleep_mode.sleep(wake_at="07:00")
    calls = (list(rig.scheduler.scheduled), rig.scheduler.cancels)
    _set(rig, "now", lambda: PENDING + timedelta(seconds=10))

    assert rig.sleep_mode.sleep().wake_at == PENDING
    assert (rig.scheduler.scheduled, rig.scheduler.cancels) == calls
    assert _ring(rig, PENDING + ALARM, monkeypatch) == WAKE_ON_TIME


@pytest.mark.parametrize("damage", ["busy", "corrupt"])
def test_a_re_sleep_that_cannot_read_the_state(tmp_path, monkeypatch, damage) -> None:
    rig = _rig(tmp_path)
    rig.sleep_mode.sleep(wake_at="07:00")
    before = rig.state_path.read_text(encoding="utf-8")
    monkeypatch.setattr(state_module, "READ_RETRY_S", 0.0)
    if damage == "corrupt":
        rig.state_path.write_text("{", encoding="utf-8")
        state = rig.sleep_mode.sleep()
        assert rig.lighting.offs == [True, False]
        assert any("earlier wake time may be lost" in note for note in state.notes)
        return

    def busy(path):
        raise PermissionError("busy")

    monkeypatch.setattr(state_module, "load_state", busy)
    with pytest.raises(SleepModeError, match="couldn't read .*nothing changed"):
        rig.sleep_mode.sleep()
    assert rig.state_path.read_text(encoding="utf-8") == before and rig.lighting.offs == [True]


def test_a_re_sleep_whose_claim_cannot_be_saved_leaves_the_sleep_on(tmp_path, monkeypatch) -> None:
    rig = _rig(tmp_path)
    before = rig.sleep_mode.sleep(wake_at="07:00")

    def full(path, state) -> None:
        raise OSError("the disk is full")

    monkeypatch.setattr(machine, "save_state", full)
    with pytest.raises(SleepModeError, match="couldn't save .*nothing changed"):
        rig.sleep_mode.sleep(wake_at="06:00")
    assert load_state(rig.state_path) == before and rig.scheduler.pending == PENDING
    assert rig.sleep_mode.status().is_keeper_running and rig.screens.powered_on == []


@pytest.mark.parametrize("keeper_dies", [False, True])
def test_a_re_sleep_keeps_the_keeper(tmp_path, keeper_dies) -> None:
    rig = _rig(tmp_path)
    first = rig.sleep_mode.sleep()
    if keeper_dies:
        rig.screens.during_power_off = lambda: rig.keeper.stop(KEEPER_PID, 1)
        with pytest.raises(SleepModeError):
            rig.sleep_mode.sleep()
        assert not rig.screens.dark and not load_state(rig.state_path).is_asleep
    else:
        again = rig.sleep_mode.sleep()
        assert (again.session_id, again.keeper_pid) == (first.session_id, first.keeper_pid)
        assert rig.keeper.stopped == []
    assert len(rig.keeper.started) == 1


def test_a_wake_lights_the_screens_before_it_has_the_lock(tmp_path) -> None:
    rig = _rig(tmp_path)
    seen: list[tuple[bool, set[str]]] = []
    waiting: list[threading.Thread] = []

    def wake_while_dark() -> None:
        rig.screens.dark.add(MAIN.device_name)
        thread = _in_thread(rig.sleep_mode.wake)[0]
        waiting.append(thread)
        seen.append((thread.is_alive(), set(rig.screens.dark)))

    rig.screens.during_power_off = wake_while_dark
    rig.sleep_mode.sleep()
    waiting[0].join(timeout=20)
    assert seen == [(True, set())]


@pytest.mark.parametrize("slow", ["whiteboard", "lights"])
def test_a_sleep_during_a_slow_wake_waits_and_stays_asleep(tmp_path, slow) -> None:
    # Regression: the wake saved "awake" over the newer sleep, or cancelled its timer.
    rig = make_rig(tmp_path)
    rig.sleep_mode.sleep()
    later: list[tuple[threading.Thread, list[object]]] = []

    def sleep_meanwhile() -> None:
        if not later:
            later.append(_in_thread(lambda: rig.sleep_mode.sleep(wake_at="07:00")))
            assert later[0][0].is_alive()

    if slow == "lights":
        rig.lighting.during_restore = sleep_meanwhile
    else:
        hide = rig.whiteboard.hide
        rig.whiteboard.hide = lambda: (sleep_meanwhile(), hide())

    rig.sleep_mode.wake()
    later[0][0].join(timeout=20)

    state = load_state(rig.state_path)
    assert state == later[0][1][0] and state.is_asleep
    assert rig.scheduler.pending == state.wake_at == PENDING


@pytest.mark.parametrize("step", ["schedule", "lights", "start_keeper", "darken"])
@pytest.mark.parametrize("replacing", [False, True])
def test_a_sleep_killed_at_a_step_never_leaves_screens_dark_without_a_keeper(
    tmp_path, step, replacing
) -> None:
    if replacing and step == "start_keeper":
        pytest.skip("a re-sleep starts no keeper")
    rig = _rig(tmp_path)
    if replacing:
        rig.sleep_mode.sleep()
    target = {
        "schedule": (rig.scheduler, "schedule"),
        "lights": (rig.lighting, "off"),
        "start_keeper": (rig.deps, "start_keeper"),
        # The projector's step, after the other monitors are already off.
        "darken": (rig.whiteboard, "show"),
    }[step]
    _killed(rig, *target)

    with pytest.raises(_Killed):
        rig.sleep_mode.sleep(wake_at="07:00")

    if not replacing:
        assert bool(rig.screens.dark) == (step == "darken")
    if replacing or rig.screens.dark:
        assert rig.sleep_mode.status().is_keeper_running
    # The lock died with it: the next command isn't held up.
    with rig.deps.lock(0, None) as outcome:
        assert outcome != BUSY


@pytest.mark.parametrize(
    "command",
    [
        lambda rig: rig.sleep_mode.sleep(wake_at="2026-10-19T23:30"),
        lambda rig: move_wake(rig.deps, "2026-10-19T23:30"),
    ],
    ids=["sleep", "move_wake"],
)
def test_a_wake_time_that_passes_while_waiting_is_refused(tmp_path, command) -> None:
    rig = make_rig(tmp_path)
    rig.sleep_mode.sleep()
    before = load_state(rig.state_path)
    clock = [NOW]
    real_lock = rig.deps.lock

    def slow_lock(timeout_s, give_up):
        clock[0] += timedelta(hours=1)
        return real_lock(timeout_s, give_up)

    _set(rig, "now", lambda: clock[0])
    _set(rig, "lock", slow_lock)
    with pytest.raises(ValueError, match="passed"):
        command(rig)
    assert load_state(rig.state_path) == before and rig.scheduler.scheduled == []


def test_sleeping_again_sets_a_pending_wake_whose_task_is_gone(tmp_path) -> None:
    rig = make_rig(tmp_path)
    rig.sleep_mode.sleep(wake_at="07:00")
    rig.scheduler.pending = None
    assert rig.sleep_mode.sleep().wake_at == rig.scheduler.pending == PENDING


def test_drop_wake_waits_for_a_newer_sleep_and_drops_its_wake(tmp_path) -> None:
    rig = make_rig(tmp_path)
    rig.sleep_mode.sleep(wake_at="07:00")
    later: list[tuple[threading.Thread, list[object]]] = []

    def drop_meanwhile() -> None:
        later.append(_in_thread(lambda: drop_wake(rig.deps)))

    rig.screens.during_power_off = drop_meanwhile
    newer = rig.sleep_mode.sleep()
    later[0][0].join(timeout=20)

    state = load_state(rig.state_path)
    assert state == dataclasses.replace(newer, wake_at=None) and rig.scheduler.pending is None


@pytest.mark.parametrize(
    "edit", [lambda deps: move_wake(deps, "08:00"), drop_wake], ids=["move", "drop"]
)
def test_an_edit_that_cannot_get_the_lock_refuses(tmp_path, edit) -> None:
    rig = make_rig(tmp_path)
    rig.sleep_mode.sleep(wake_at="07:00")

    @contextmanager
    def busy(timeout_s, give_up):
        yield BUSY

    _set(rig, "lock", busy)
    with pytest.raises(WakeEditError, match="try again"):
        edit(rig.deps)
    assert rig.scheduler.pending == PENDING

"""The fake PC for the randomized overlap test: screens, lock, wake timer and lights.

Every fake call takes a turn and moves the clock, so lock waits run out. A seed decides
which monitors go off and which get a black window, when the projector drops off the
list, and whether calls fail. The keepers are in world_keepers.py.
"""

import random
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from signal_displays import Monitor
from support.fakes import MAIN, PROJECTOR, SIDE
from support.turns import Actor, Turns
from support.world_keepers import Keepers

from sleepmode.control import SleepDeps, SleepMode
from sleepmode.control.lock import BUSY, GAVE_UP, LOCKED, UNUSABLE
from sleepmode.hyprland.input_watch import WAKE_SETTLE_S
from sleepmode.lighting import LightingReport
from sleepmode.schedule import ScheduleError
from sleepmode.screens import BLACK_WINDOW, DDC_OFF, DPMS_OFF, MonitorResult

START = datetime(2026, 10, 19, 23, 0)
CALL_FAILS = 0.15  # how often each call fails, in a seed where calls do
PROJECTOR_MOVES = 0.03  # per call, in a seed whose projector comes and goes


class World(Keepers):
    def __init__(self, seed: int, state_path: Path, failing_runs: float) -> None:
        self.rng = random.Random(seed)
        self.is_linux = seed % 2 == 1
        self.turns = Turns()
        self.state_path = state_path
        self.clock = 0.0
        off = DPMS_OFF if self.is_linux else DDC_OFF
        monitors = (MAIN, PROJECTOR, SIDE)
        self.methods = {m.device_name: self.rng.choice((off, BLACK_WINDOW)) for m in monitors}
        self.has_flaky_projector = self.rng.random() < 0.5
        self.is_projector_listed = True
        # Dark monitors Windows didn't list when the last wake powered on: a limit.
        self.missed: set[str] = set()
        self.can_fail = self.rng.random() < failing_runs
        self.has_failed = False  # some call really did
        self.has_been_killed = False
        self.has_run_unlocked = False
        self.dark: set[str] = set()
        self.timer: datetime | None = None
        self.look, self.snapshot = "day", None
        self.holder: Actor | None = None
        self.unlockable: set[str] = set()  # actors the lock file fails for
        self.broken: list[str] = []
        self.trace: list[str] = []
        self.init_keepers()
        self.sleep_mode = SleepMode(self.deps())

    def now(self) -> datetime:
        return START + timedelta(seconds=self.clock)

    def note(self, words: str) -> None:
        actor = self.turns.current
        self.trace.append(f"{self.clock:8.1f} {actor.name}: {words}")

    def step(self, words: str, slow: float = 0.0) -> None:
        """One fake call: a turn, and time passing (now and then a lot)."""
        self.turns.switch()
        self.clock += 0.05
        if slow and self.rng.random() < 0.3:
            self.clock += slow
        if self.has_flaky_projector and self.rng.random() < PROJECTOR_MOVES:
            self.is_projector_listed = not self.is_projector_listed
            self.trace.append(f"{self.clock:8.1f} projector listed: {self.is_projector_listed}")
        self.note(words)

    def fails(self, what: str) -> bool:
        """Whether this call fails."""
        if not self.can_fail or self.rng.random() >= CALL_FAILS:
            return False
        self.has_failed = True
        self.note(f"that {what} FAILED")
        return True

    def require_lock(self, what: str) -> None:
        actor = self.turns.current
        if self.holder is not actor and not actor.is_unlocked:
            self.broken.append(f"{actor.name} did {what} without the lock")

    @contextmanager
    def lock(self, timeout_s: float, give_up: Callable[[], bool] | None):
        actor = self.turns.current
        actor.is_unlocked = False
        deadline = self.clock + timeout_s
        outcome = UNUSABLE if actor.name in self.unlockable else None
        while outcome is None:
            self.turns.switch()
            if self.holder is None or not self.holder.is_runnable:  # the OS drops it
                self.holder, outcome = actor, LOCKED
            elif give_up is not None and give_up():
                outcome = GAVE_UP
            elif self.clock >= deadline:
                outcome = BUSY
            else:
                self.clock += 0.1
        # Only a wake goes ahead without it; anything else that did would be caught.
        if outcome in (BUSY, UNUSABLE) and actor.is_wake:
            actor.is_unlocked = True
            self.has_run_unlocked = True
        self.note(f"lock {outcome}")
        try:
            yield outcome
        finally:
            if self.holder is actor:
                self.holder = None

    # Screens
    def list_monitors(self) -> list[Monitor]:
        return [MAIN, *([PROJECTOR] if self.is_projector_listed else []), SIDE]

    def power_off(self, monitors: list[Monitor]) -> list[MonitorResult]:
        self.step("power_off " + ",".join(m.friendly_name for m in monitors), slow=3)
        self.require_lock("power_off")
        results = []
        for m in monitors:
            method = self.methods[m.device_name]
            if method != BLACK_WINDOW:
                self.dark.add(m.device_name)
            rect = (m.x, m.y, m.width, m.height)
            results.append(MonitorResult(m.device_name, m.friendly_name, method, "", rect))
        return results

    def power_on(self, monitors: list[Monitor]) -> dict[str, str]:
        was_listed = self.is_projector_listed  # as when the caller listed the displays
        self.step("power_on " + ",".join(m.friendly_name for m in monitors))
        if not self.is_linux:
            self.dark -= {m.device_name for m in monitors}
            self.missed = set() if was_listed else self.dark & {PROJECTOR.device_name}
            return {}
        self.dark.clear()
        if self.guard is not None:
            self.guard.woken_at = self.clock + WAKE_SETTLE_S
            self.guard = None
        return {}

    # Whiteboard
    def show(self, seed: int = 0) -> None:
        self.step("whiteboard show", slow=5)

    def hide(self) -> None:
        self.step("whiteboard hide", slow=12)

    def is_showing(self) -> bool:
        self.step("whiteboard is_showing")
        return True

    # Wake timer. Clears, takes a turn, then sets, as systemd does.
    def schedule(self, when: datetime) -> None:
        self.step("schedule", slow=3)
        self.require_lock("schedule")
        if self.fails("schedule"):
            if self.rng.random() < 0.5:
                self.timer = None
            raise ScheduleError("refused")
        self.timer = None
        self.step(f"schedule sets {when:%H:%M:%S}")
        self.timer = when

    def cancel(self) -> bool:
        self.step("cancel")
        self.require_lock("cancel")
        if self.fails("cancel"):
            raise ScheduleError("refused")
        had, self.timer = self.timer is not None, None
        return had

    def task_time(self) -> datetime | None:
        return self.timer

    # Lights, with no `day` profile: off snapshots them, restore loads the snapshot.
    def off(self, may_snapshot: bool) -> LightingReport:
        self.step(f"lights off may_snapshot={may_snapshot}", slow=20)
        self.require_lock("lights off")
        if may_snapshot or self.snapshot is None:
            if self.look == "black":
                self.broken.append(f"{self.turns.current.name} saved black as the snapshot")
            self.snapshot = self.look
        self.step("lights go black")
        self.require_lock("lights off")
        self.look = "black"
        return LightingReport(lines=("off",))

    def restore(self) -> LightingReport:
        self.step("lights back", slow=20)
        self.require_lock("lights back")
        if self.fails("restore"):
            return LightingReport(notes=("couldn't",), has_failed=True)
        if self.snapshot is not None:
            self.look = self.snapshot
        return LightingReport(lines=("back",))

    def deps(self) -> SleepDeps:
        return SleepDeps(
            state_path=self.state_path,
            list_monitors=self.list_monitors,
            projector_match="PROJ-1",
            screens=self,
            whiteboard=self,
            start_whiteboard=lambda: True,
            scheduler=self,
            lighting=self,
            start_keeper=self.start_keeper,
            stop_keeper=self.stop_keeper,
            is_alive=self.is_alive,
            now=self.now,
            grace_s=5.0,
            lock=self.lock,
        )

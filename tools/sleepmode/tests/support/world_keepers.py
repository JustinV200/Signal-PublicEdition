"""The fake PC's keepers: the real run_keeper against a fake input watch.

On "linux" the watch is one guard inside the compositor that a screen power-on removes
(telling its keeper, as hyprland.input_watch does), and systemd's ExecStopPost runs a
wake however a keeper ends; on "windows" every watch is its own. A keeper on its way
out takes a while to close, alive but seeing no input.
"""

from types import SimpleNamespace

import sleepmode.keeper.run as keeper_run
from sleepmode import wiring
from sleepmode.keeper import KeeperOptions, KeeperProcess

CLOSE_S = 10.0  # the longest a keeper takes to close
STOP_WAIT_S = 5.0  # how long stop_keeper gives one before ending it
FIRST_PID = 1000


class Keepers:
    """World's keeper half; it uses World's clock, turns, rng and sleep_mode."""

    def init_keepers(self) -> None:
        self.keepers: dict[int, SimpleNamespace] = {}
        self.guard: SimpleNamespace | None = None  # linux: the one installed watch

    def is_alive(self, pid: int, created: int | None = None) -> bool:
        return pid in self.keepers and self.keepers[pid].actor.is_runnable

    def is_watching(self, keeper: SimpleNamespace) -> bool:
        """Whether real input would reach this keeper."""
        watch = keeper.watch
        if not keeper.actor.is_runnable or watch is None or watch.is_closed:
            return False
        return not self.is_linux or self.guard is watch

    def start_keeper(self, options: KeeperOptions) -> KeeperProcess:
        self.step("start keeper")
        pid = FIRST_PID + len(self.keepers)
        keeper = SimpleNamespace(session=options.session_id, watch=None, pid=pid)
        keeper.actor = self.turns.spawn(f"keeper{pid}", lambda: self._keep(options, keeper))
        keeper.actor.is_wake = True
        self.keepers[pid] = keeper
        while keeper.watch is None and keeper.actor.is_runnable:
            self.turns.switch()
        if not keeper.actor.is_runnable:
            raise OSError("the keeper exited straight away")
        return KeeperProcess(pid, created=pid)

    def _keep(self, options: KeeperOptions, keeper: SimpleNamespace) -> None:
        try:
            keeper_run.run_keeper(
                options, wiring.read_state_for_keeper, self.sleep_mode.wake, now=self.now
            )
        finally:
            if keeper.actor.is_runnable:
                self.keeper_gone(keeper)

    def keeper_gone(self, keeper: SimpleNamespace) -> None:
        """systemd's ExecStopPost: it runs however the keeper ended."""
        if self.is_linux:
            actor = self.turns.spawn(
                f"stoppost{keeper.pid}",
                lambda: self.sleep_mode.wake("keeper-died", keeper.session),
            )
            actor.is_wake = True

    def stop_keeper(self, pid: int, created: int | None) -> None:
        keeper = self.keepers[pid]
        if keeper.actor is self.turns.current:
            return
        deadline = self.clock + STOP_WAIT_S
        while keeper.actor.is_runnable and self.clock < deadline:
            self.turns.switch()
            self.clock += 0.25
        if keeper.actor.is_runnable:
            self.note(f"killed hung {keeper.actor.name}")
            self.kill_keeper(keeper)

    def kill_keeper(self, keeper: SimpleNamespace) -> None:
        keeper.actor.killed = True
        self.keeper_gone(keeper)

    def watch(self, grace_s: float, mouse: object) -> SimpleNamespace:
        """The InputWatch of the keeper that's starting."""
        keeper = self.keepers[int(self.turns.current.name.removeprefix("keeper"))]
        watch = SimpleNamespace(
            armed_at=self.clock + grace_s, has_input=False, woken_at=None, is_closed=False
        )
        watch.has_new_input = lambda: (
            watch.has_input or (watch.woken_at is not None and self.clock >= watch.woken_at)
        )
        watch.close = lambda: self._close(watch)
        keeper.watch = self.guard = watch
        return watch

    def _close(self, watch: SimpleNamespace) -> None:
        watch.is_closed = True
        if self.guard is watch:
            self.guard = None
        done_at = self.clock + self.rng.uniform(0, CLOSE_S)
        while self.clock < done_at:
            self.turns.switch()
            self.clock += 0.5

    def press_key(self) -> None:
        if self.is_linux:
            # The guard lives in the compositor: it works with its keeper dead too.
            watches = [self.guard] if self.guard is not None else []
        else:
            watches = [k.watch for k in self.keepers.values() if self.is_watching(k)]
        for watch in watches:
            if self.clock >= watch.armed_at:
                watch.has_input = True
                if self.is_linux:
                    self.dark.clear()

    def wait_for_messages(self, timeout_s: float) -> None:
        self.turns.switch()
        self.clock += timeout_s

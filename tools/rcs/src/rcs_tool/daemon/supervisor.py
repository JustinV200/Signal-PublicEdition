"""SyncSupervisor: keeps `gmcli sync --follow` running, restarting it with backoff.

The backoff doubles from INITIAL_BACKOFF_S up to MAX_BACKOFF_S and resets after
a run that lasted STABLE_RUN_S. CRASH_LOOP_EXITS exits within CRASH_LOOP_WINDOW_S
is a crash loop (a health alert). Time is passed in (monotonic seconds) so tests
can drive it without sleeping.

`restart(now, reason)` replaces a running child at once (not counted as a
crash). The daemon uses it after its own sends and when doctor says the
connection is disconnected while the child has run for STALE_RESTART_AFTER_S:
at P2-T0 a separate `gmcli send` process left the store saying phone
"unknown" / transport "disconnected" under a running `sync --follow`.
"""

import logging
import subprocess
from collections import deque
from collections.abc import Callable

from rcs_tool.engine import EngineError

log = logging.getLogger(__name__)

INITIAL_BACKOFF_S = 5.0
MAX_BACKOFF_S = 300.0
STABLE_RUN_S = 600.0
CRASH_LOOP_EXITS = 5
CRASH_LOOP_WINDOW_S = 600.0
STOP_WAIT_S = 10.0
# A fresh sync reports itself connected well within this; the floor also spaces
# out stale restarts while the phone is really offline.
STALE_RESTART_AFTER_S = 300.0


class SyncSupervisor:
    """Starts, watches and restarts the sync process."""

    def __init__(self, start_child: Callable[[], subprocess.Popen]) -> None:
        """Args: start_child: starts `gmcli sync --follow` (Engine.start_sync with its log)."""
        self._start_child = start_child
        self._child: subprocess.Popen | None = None
        self._started_at = 0.0
        self._next_start = 0.0
        self._backoff = INITIAL_BACKOFF_S
        self._exits: deque[float] = deque()

    def tick(self, now: float, may_run: bool) -> None:
        """Notice an exit, then start or stop the child as needed.

        Args:
            now: Monotonic seconds.
            may_run: False while not paired or a re-pair is needed (stops a running child).
        """
        if self._child is not None and self._child.poll() is not None:
            self._on_exit(now, self._child.returncode)
        if not may_run:
            self.stop()
            return
        if self._child is None and now >= self._next_start:
            self._start(now)

    def is_crash_looping(self, now: float) -> bool:
        """Whether the child exited CRASH_LOOP_EXITS times within the last window."""
        while self._exits and now - self._exits[0] > CRASH_LOOP_WINDOW_S:
            self._exits.popleft()
        return len(self._exits) >= CRASH_LOOP_EXITS

    def restart(self, now: float, reason: str) -> None:
        """Replace a running child now; does nothing when none is running.

        Args:
            now: Monotonic seconds.
            reason: For the log.
        """
        if self._child is None:
            return
        log.info("restarting gmcli sync: %s", reason)
        self.stop()
        self._start(now)

    def restart_if_stale(self, now: float) -> None:
        """Restart a child that has run STALE_RESTART_AFTER_S yet reads as disconnected."""
        if self._child is not None and now - self._started_at >= STALE_RESTART_AFTER_S:
            self.restart(now, "doctor says disconnected while sync runs")

    def stop(self) -> None:
        """Stop the child if it's running (kill it if it doesn't stop in STOP_WAIT_S)."""
        if self._child is None:
            return
        child, self._child = self._child, None
        if child.poll() is not None:
            return
        # TerminateProcess on Windows: gmcli gets no Ctrl-C, but its SQLite (WAL) is crash-safe.
        child.terminate()
        try:
            child.wait(STOP_WAIT_S)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        log.info("gmcli sync stopped")

    def _start(self, now: float) -> None:
        try:
            self._child = self._start_child()
        except (EngineError, OSError) as error:
            # Counted like an exit, for the backoff and the crash-loop count.
            log.error("couldn't start gmcli sync: %s", error)
            self._on_exit(now, None)
            return
        self._started_at = now
        log.info("gmcli sync started")

    def _on_exit(self, now: float, exit_code: int | None) -> None:
        ran_s = now - self._started_at if self._child is not None else 0.0
        self._child = None
        self._exits.append(now)
        if ran_s >= STABLE_RUN_S:
            self._backoff = INITIAL_BACKOFF_S
        self._next_start = now + self._backoff
        log.warning("gmcli sync exited (code %s); restart in %.0f s", exit_code, self._backoff)
        self._backoff = min(self._backoff * 2, MAX_BACKOFF_S)

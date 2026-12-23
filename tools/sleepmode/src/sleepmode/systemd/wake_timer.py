"""SystemdWakeTimer: the one-shot wake task on Linux, a transient systemd user timer.

The counterpart of sleepmode.schedule.WakeScheduler. It needs no daemon and runs even if
the keeper is dead.
"""

import logging
import subprocess
from datetime import datetime
from pathlib import Path

from sleepmode.schedule import ScheduleError
from sleepmode.shared.units import RunCommand, run_command, run_systemctl, run_unit

log = logging.getLogger(__name__)

WAKE_UNIT = "signal-sleepmode-wake"
# `systemctl stop` of a unit that isn't loaded.
_NOT_LOADED_RC = 5


class SystemdWakeTimer:
    """Creates, replaces and removes the one wake timer (meets control.deps.Scheduler)."""

    def __init__(self, command: list[str], cwd: Path, run: RunCommand = run_command) -> None:
        """Args: command is the argv the timer runs, cwd its working directory, run the
        runner for systemctl and systemd-run (a fake in tests)."""
        self._command = command
        self._cwd = cwd
        self._run = run

    def schedule(self, when: datetime) -> None:
        """Set the timer for `when` (naive local), replacing any earlier one.

        A timer that has fired leaves its service holding the unit name while its wake
        runs, so that is stopped first. cancel() mustn't: that wake would stop itself. If
        the new one can't be made there is no timer, and only the keeper wakes.

        Raises:
            ScheduleError: systemd refused.
            OSError, subprocess.SubprocessError: systemd couldn't be run or hung.
        """
        stopped = run_systemctl(["stop", f"{WAKE_UNIT}.service"], self._run)
        if stopped.returncode not in (0, _NOT_LOADED_RC):
            log.warning("couldn't stop the fired wake: %s", stopped.stderr.strip())
        self.cancel()
        try:
            self._create(when)
        except (OSError, subprocess.SubprocessError) as error:
            raise ScheduleError(f"couldn't set the wake timer: {error}") from error
        log.info("wake timer set for %s", when.isoformat(timespec="minutes"))

    def cancel(self) -> bool:
        """Stop the timer if there is one.

        Returns:
            True if a timer was stopped, False if there was none.

        Raises:
            ScheduleError: systemctl failed for another reason.
        """
        completed = run_systemctl(["stop", f"{WAKE_UNIT}.timer"], self._run)
        if completed.returncode == _NOT_LOADED_RC:
            return False
        if completed.returncode != 0:
            raise ScheduleError(f"couldn't stop the wake timer: {completed.stderr.strip()}")
        log.info("wake timer removed")
        return True

    def task_time(self) -> datetime | None:
        """When the timer will fire, as naive local time, or None when there is no timer.

        Raises:
            ScheduleError: The timer can't be read.
        """
        completed = run_systemctl(
            [
                "show",
                f"{WAKE_UNIT}.timer",
                "-p",
                "LoadState",
                "-p",
                "NextElapseUSecRealtime",
                "--timestamp=unix",
            ],
            self._run,
        )
        values = dict(line.split("=", 1) for line in completed.stdout.splitlines() if "=" in line)
        if completed.returncode != 0:
            raise ScheduleError(f"couldn't read the wake timer: {completed.stderr.strip()}")
        if values.get("LoadState") == "not-found":
            return None
        stamp = values.get("NextElapseUSecRealtime", "")
        if not stamp.startswith("@") or not stamp[1:].isdigit():
            raise ScheduleError("couldn't read the wake timer's time")
        return datetime.fromtimestamp(int(stamp[1:]))

    def _create(self, when: datetime) -> None:
        run_unit(WAKE_UNIT, self._command, cwd=self._cwd, timer_at=when, run=self._run)

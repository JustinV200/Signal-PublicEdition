"""Tests for the systemd wake timer, against a fake systemctl and systemd-run."""

import subprocess
from datetime import datetime
from pathlib import Path

from sleepmode.systemd import SystemdWakeTimer

OLD = datetime(2026, 12, 23, 7, 0)
NEW = datetime(2026, 12, 23, 8, 30)


class FakeSystemd:
    """Holds the one timer's time."""

    def __init__(self, at: datetime | None = None) -> None:
        self.at = at
        self.stopped: list[str] = []

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        code, out = 0, ""
        if args[1:3] == ["--user", "stop"]:
            self.stopped.append(args[3])
            if args[3].endswith(".service"):
                return subprocess.CompletedProcess(args, 5, "", "")
        if args[0] == "systemd-run":
            wanted = next(a for a in args if a.startswith("--on-calendar=")).split("=", 1)[1]
            self.at = datetime.strptime(wanted, "%Y-%m-%d %H:%M:%S")
        elif args[2] == "stop":
            code, self.at = (0 if self.at else 5), None
        elif self.at is None:
            out = "LoadState=not-found\n"
        else:
            out = f"NextElapseUSecRealtime=@{int(self.at.timestamp())}\nLoadState=loaded\n"
        return subprocess.CompletedProcess(args, code, out, "")


def _timer(systemd: FakeSystemd) -> SystemdWakeTimer:
    return SystemdWakeTimer(["python"], Path("."), run=systemd)


def test_a_new_time_replaces_the_timer_and_cancel_says_if_there_was_one() -> None:
    timer = _timer(FakeSystemd(at=OLD))
    assert timer.task_time() == OLD
    timer.schedule(NEW)
    assert timer.task_time() == NEW
    assert timer.cancel() is True
    assert (timer.cancel(), timer.task_time()) == (False, None)


def test_only_setting_a_time_stops_the_fired_wake_service() -> None:
    systemd = FakeSystemd(at=OLD)
    timer = _timer(systemd)
    timer.schedule(NEW)
    assert systemd.stopped[0] == "signal-sleepmode-wake.service"
    systemd.stopped.clear()
    timer.cancel()  # a wake cancels: stopping the service there would stop itself
    assert systemd.stopped == ["signal-sleepmode-wake.timer"]

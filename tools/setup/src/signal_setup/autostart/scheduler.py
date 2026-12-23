"""The Scheduler protocol `setup autostart` acts through, and the one for this OS.

Two backends implement it: backends/windows_tasks.py (Task Scheduler) and
backends/systemd_units.py (systemd user units). Nothing else in autostart knows which one
runs. A task is named as its backend names it: a Task Scheduler task name, or a unit name
with its suffix ("signal-calendar-sync.timer").
"""

from dataclasses import dataclass
from typing import Protocol

from signal_setup import platforms


class AutostartRefused(RuntimeError):
    """A change setup won't make, with the reason in words (the CLI prints it, exit 1).
    Lives here so both backends and edit.py can raise it without a cycle."""


@dataclass(frozen=True)
class TaskState:
    """Whether a task starts on its trigger (enabled) and whether it runs now, and when it
    runs next (ISO 8601 with its UTC offset, or None: a logon task, a disabled one, or a
    backend that can't tell). last_run is when it last started (same format; None when it
    never ran) and last_result how it ended: "ok", "failed" or None (never ran, running now,
    or unknown). `when` is what triggers it, JSON-ready: {"kind": "logon"},
    {"kind": "daily", "times": ["07:00"]}, {"kind": "interval", "minutes": 10},
    {"kind": "other"}, or None (a missing task, or a backend that can't tell)."""

    enabled: bool
    running: bool
    next_run: str | None = None
    last_run: str | None = None
    last_result: str | None = None
    when: dict | None = None


class Scheduler(Protocol):
    """What `setup autostart` needs from a task backend."""

    def states(self) -> dict[str, TaskState]:
        """Each Signal task's name and state."""
        ...

    def enable(self, name: str) -> None:
        """Let the task start on its trigger."""
        ...

    def disable(self, name: str) -> None:
        """Stop its trigger starting it. A running process keeps running."""
        ...

    def start(self, name: str) -> None:
        """Run the task now."""
        ...

    def stop(self, name: str) -> None:
        """End the task's running processes and the task itself."""
        ...

    def remove(self, name: str) -> None:
        """Delete the task or unit. A running process keeps running."""
        ...

    def set_daily(self, name: str, times: list[str]) -> None:
        """Replace its triggers with one daily trigger per "HH:MM"."""
        ...

    def set_interval(self, name: str, minutes: int) -> None:
        """Set its repeat interval."""
        ...

    def command_lines(self) -> list[str]:
        """Every running process's command line (empty when the backend can't tell)."""
        ...


def default_scheduler() -> Scheduler:
    """The backend for this OS: Task Scheduler on Windows, systemd user units on Linux.

    Raises:
        KeyError: on any other OS (the message is for the user).
    """
    # Imported here: each backend imports TaskState from this file.
    if platforms.current() == platforms.WINDOWS:
        from signal_setup.autostart.backends import WindowsScheduler

        return WindowsScheduler()
    if platforms.current() == platforms.LINUX:
        from signal_setup.autostart.backends import SystemdScheduler

        return SystemdScheduler()
    raise KeyError("autostart runs on Windows and Linux only")

"""The two Scheduler backends (Task Scheduler on Windows, systemd user units on Linux) and the
systemd unit-file writer. They are the only code that touches real tasks.

Public API: WindowsScheduler, SystemdScheduler, UnitSpec, write_units, render_desktop and
DEFAULT_UNIT_DIR.
"""

from signal_setup.autostart.backends.systemd_units import SystemdScheduler
from signal_setup.autostart.backends.unit_files import (
    DEFAULT_UNIT_DIR,
    UnitSpec,
    render_desktop,
    write_units,
)
from signal_setup.autostart.backends.windows_tasks import WindowsScheduler

__all__ = [
    "DEFAULT_UNIT_DIR",
    "SystemdScheduler",
    "UnitSpec",
    "WindowsScheduler",
    "render_desktop",
    "write_units",
]

"""Autostart: turn each Signal tool's scheduled task (at logon or on a schedule) on or off,
remove it, or change when it runs.

`setup autostart` lists the tasks data/tools.json's `autostart` names (each row has `when`,
`protected` and `impact`), and turns one on or off. `remove` deletes a task (refused for a
protected one: console, sessions, scheduler); `set --when` changes the live task's time
(daily "07:00,19:00", or an interval "15min"; edit.py, when.py). It edits only the live
task: re-running the tool's own setup step puts its default time back. A removed task reads
`missing`, and setup offers Set up again. scheduler.py is the Scheduler protocol;
backends/ (windows_tasks.py for Task Scheduler, systemd_units.py and unit_files.py for systemd
user units) holds its two backends and the only code that touches real tasks;
register.py registers a missing task through the tool's own setup step.

Public API: AutostartRefused, Change, Deps, Scheduler, default_scheduler, list_autostart,
remove_autostart, set_autostart, set_when, and rows, ON and MISSING (each task's row,
read by `setup active` to stop or start a tool's tasks).
"""

from signal_setup.autostart.command import (
    MISSING,
    ON,
    Change,
    Deps,
    check_autostart,
    list_autostart,
    rows,
    set_autostart,
)
from signal_setup.autostart.edit import remove_autostart, set_when
from signal_setup.autostart.scheduler import AutostartRefused, Scheduler, default_scheduler

__all__ = [
    "MISSING",
    "ON",
    "AutostartRefused",
    "Change",
    "Deps",
    "Scheduler",
    "check_autostart",
    "default_scheduler",
    "list_autostart",
    "remove_autostart",
    "rows",
    "set_autostart",
    "set_when",
]

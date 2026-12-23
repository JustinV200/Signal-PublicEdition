"""The one platform switch: Task Scheduler (task.py) on Windows, a systemd timer (timer.py)
elsewhere. Each function calls the one picked, so tests can swap it."""

import sys

from jobhunt_tool.schedule.task import Runner, run_program

if sys.platform == "win32":
    from jobhunt_tool.schedule import task as _backend

    SCHEDULER_NAME = "Task Scheduler"
else:
    from jobhunt_tool.schedule import timer as _backend

    SCHEDULER_NAME = "The timer"


def apply_plan(plan: dict, runner: Runner = run_program) -> str:
    """Set the run times. 'applied' or 'missing'; raises TaskError."""
    return _backend.apply_plan(plan, runner)


def read_task_state(runner: Runner = run_program) -> str:
    """'on', 'off', 'missing' or 'unknown'."""
    return _backend.read_task_state(runner)


def read_task_times(runner: Runner = run_program) -> list[str] | None:
    """The scheduled run times as HH:MM, or None when unknown."""
    return _backend.read_task_times(runner)


def read_task_slots(runner: Runner = run_program) -> dict[str, tuple[str, ...]] | None:
    """The scheduled run times with their days, or None when unknown or not that simple."""
    return _backend.read_task_slots(runner)


def start_task(runner: Runner = run_program) -> None:
    """Start a run now; raises TaskError."""
    _backend.start_task(runner)

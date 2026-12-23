"""`setup autostart <tool> remove` and `set --when`: delete a task, or change when it runs.

Both print the task's row as JSON with a `messages` line, like `on` and `off` do
(command.py). A refusal raises AutostartRefused, which the CLI prints as
`setup autostart: <words>` with exit 1. Removing a task leaves setup's record alone
(detect.py doesn't look at tasks): the row reads `missing`, and `on` registers it again.
`remove` acts on the live task through the Scheduler. `set` writes the tool's settings file
and re-registers when the entry has `when_setting` (owner.py), so the settings and the task
agree; otherwise it edits only the live task.
"""

import json
from pathlib import Path

from signal_setup import platforms
from signal_setup.autostart.command import entry_for, task_name, task_row, task_state
from signal_setup.autostart.owner import owner_refusal, set_through_setting
from signal_setup.autostart.scheduler import AutostartRefused, Scheduler
from signal_setup.autostart.when import DAILY, parse_when

STILL_RUNNING = " It's still running until you stop it or log out."


def _print_row(root: Path, tool: str, scheduler: Scheduler, words: str) -> None:
    """Print the tool's task row, re-read from the scheduler, with `words` as its message."""
    entry = entry_for(tool)
    task = task_state(root, entry, scheduler.states())
    print(json.dumps({**task_row(root, entry, task), "messages": [words]}, indent=2))


def remove_autostart(root: Path, tool: str, scheduler: Scheduler) -> int:
    """Delete one tool's task and print its row (now missing). Returns 0.

    Raises:
        KeyError: the tool has no scheduled task.
        AutostartRefused: the entry is protected, or the task isn't set up.
        RuntimeError: Task Scheduler (or systemctl) refused.
    """
    entry = entry_for(tool)
    name = task_name(root, entry)
    if entry.protected:
        raise AutostartRefused(f"{entry.name or tool} can't be removed here: {entry.protected}")
    task = task_state(root, entry, scheduler.states())
    if task is None:
        raise AutostartRefused(f"'{name}' isn't set up, so there's nothing to remove")
    scheduler.remove(name)
    words = f"Removed '{name}'." + (f" {entry.impact}" if entry.impact else "")
    _print_row(root, tool, scheduler, words + (STILL_RUNNING if task.running else ""))
    return 0


def _times_in_words(times: list[str]) -> str:
    """["07:00", "12:00", "19:00"] as "07:00, 12:00 and 19:00"."""
    return " and ".join([", ".join(times[:-1]), times[-1]] if len(times) > 1 else times)


def set_when(root: Path, tool: str, when_text: str, scheduler: Scheduler) -> int:
    """Change when one tool's task runs and print its row. Returns 0.

    Args:
        when_text: "HH:MM[,HH:MM...]" for a daily task, or "<N>min" for an interval one.

    Raises:
        KeyError: the tool has no scheduled task.
        AutostartRefused: the task isn't set up, `when_text` doesn't fit its trigger, the tool
            keeps its own times, or the setting refused the value.
        RuntimeError: Task Scheduler (or systemctl) refused, or re-registering failed.
    """
    entry = entry_for(tool)
    name = task_name(root, entry)
    task = task_state(root, entry, scheduler.states())
    if task is None:
        raise AutostartRefused(
            f"'{name}' isn't set up, so there's no time to change; turn it on first"
        )
    kind, value = parse_when(when_text, task.when)
    refusal = owner_refusal(entry)
    if refusal:
        raise AutostartRefused(refusal)
    if kind == DAILY:
        words = f"Changed '{name}' to daily at {_times_in_words(value)}."
    else:
        words = f"Changed '{name}' to every {value} minutes."
    if entry.when_setting and platforms.current() == platforms.WINDOWS:
        set_through_setting(root, entry, kind, value)
        if not task.enabled:  # re-registering enables the task; a paused one stays paused
            try:
                scheduler.disable(name)
            except Exception as error:
                raise RuntimeError(
                    f"re-registered '{name}', but couldn't pause it again ({error})"
                ) from error
    # TODO: Linux timers still change only the live unit, so they can drift from settings.
    elif kind == DAILY:
        scheduler.set_daily(name, value)
    else:
        scheduler.set_interval(name, value)
    _print_row(root, tool, scheduler, words)
    return 0

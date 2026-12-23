"""`setup autostart [tool on|off]`: list Signal's scheduled tasks, or turn one on or off.

Which tasks there are comes from data/tools.json's `autostart` list (registry.autostarts).
With no tool it prints one JSON row per task: tool, name, task, trigger, state (on,
off, missing), running, next_run and last_run (ISO 8601 or null), last_result ("ok", "failed" or
null: never run, still running, or unknown), `when` (what triggers it, see when.py; null when
missing), and `protected` and `impact` (the entry's words, or null; edit.py). A missing
task is listed only when setup can register it here: its tool is set up (every required
step done, or found set up by hand, detect.py), or for rcs's Windows entry its register
script is in this checkout. A tool never set up isn't offered: its register script would make
a task that can't run (no venv, no config).

`running` is also true for a registered task whose daemon was started by hand (Windows:
the entry's `process` markers appear in some running process's command line, processes.py).

Off disables the task through Task Scheduler's COM API (Enabled = false): its definition
stays, and a running process keeps running unless `--stop` is given. On enables it, or
registers a missing one through the tool's own step (register.ps1 -TaskOnly and the
like, never -RunNow); it starts now only with `--start`. Registering never replaces an
existing task, so a daemon's MultipleInstances IgnoreNew guard stays as its register.ps1
set it, and `--start` skips a task that is already running.
"""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from signal_setup import detect, platforms, progress, registry
from signal_setup.autostart.backends import DEFAULT_UNIT_DIR
from signal_setup.autostart.drift import outside_words
from signal_setup.autostart.processes import is_started_by_hand
from signal_setup.autostart.register import register_task
from signal_setup.autostart.scheduler import Scheduler, TaskState
from signal_setup.registry import Autostart

ON, OFF, MISSING = "on", "off", "missing"
UNIT_DIR = DEFAULT_UNIT_DIR  # where Linux unit files live (a test points it elsewhere)
# Exit codes, as the other commands give them: 1 a task couldn't be set up.
EXIT_FAILED = 1
# The register scripts take the script path after this flag.
FILE_FLAG = "-File"

Register = Callable[[Path, Autostart], bool]


@dataclass(frozen=True)
class Change:
    """One `setup autostart <tool> on|off` request and its flags."""

    tool: str
    turn_on: bool
    start: bool = False
    stop: bool = False


@dataclass(frozen=True)
class Deps:
    """What set_autostart acts through: the Task Scheduler and how a missing task registers."""

    scheduler: Scheduler
    register: Register = register_task


def _port(root: Path) -> int:
    """The console's port, from progress (the default when none is stored)."""
    return progress.stored_port(progress.load(root)["answers"], lambda _: None)


def task_name(root: Path, entry: Autostart) -> str:
    """The task's name, with {checkout} (the repo folder's name) and {port} filled in."""
    on_linux = platforms.current() == platforms.LINUX and entry.unit
    if "{" not in entry.task and not on_linux:
        return entry.task
    port = _port(root)
    if on_linux:  # systemd names it by unit file (signal-console@8790.service)
        unit = next(u for u in registry.units() if u.id == entry.unit)
        return unit.enabled_name(str(port))
    return entry.task.format(checkout=root.name, port=port)


def entries_here() -> list[Autostart]:
    """The autostart entries with a task on this OS: its step applies here, and an entry
    with only its own PowerShell argv (rcs's Windows one) is Windows-only."""
    platform = platforms.current()
    return [
        e
        for e in registry.autostarts()
        if (
            e.step in {s.id for s in progress.applicable_steps(registry.by_id(e.tool), platform)}
            if e.step
            else platform == platforms.WINDOWS
        )
    ]


def task_state(root: Path, entry: Autostart, states: dict[str, TaskState]) -> TaskState | None:
    """The task's state, or None when missing. A disabled template instance isn't linked,
    so systemd doesn't list it: its template file says it's installed, just off."""
    task = states.get(task_name(root, entry))
    if task is None and platforms.current() == platforms.LINUX and entry.unit:
        unit = next(u for u in registry.units() if u.id == entry.unit)
        if unit.name.endswith("@") and (UNIT_DIR / f"{unit.name}.service").is_file():
            return TaskState(enabled=False, running=False)
    return task


def _is_registrable(root: Path, entry: Autostart, set_up: Callable[[], frozenset[str]]) -> bool:
    """True when setup can register the missing task: its tool is in `set_up()` (called
    only for a step entry), or its script is here (an entry with its own argv)."""
    if entry.step:
        return entry.tool in set_up()
    if FILE_FLAG not in entry.argv:
        return False
    return (root / entry.argv[entry.argv.index(FILE_FLAG) + 1]).is_file()


def task_row(
    root: Path, entry: Autostart, task: TaskState | None, command_lines: Sequence[str] = ()
) -> dict[str, Any]:
    """One task's row: whose it is, its trigger, on/off/missing and whether it runs now
    (also when its daemon was started by hand: `command_lines` holds a marker of it)."""
    by_hand = (
        task is not None
        and bool(entry.process and command_lines)
        and is_started_by_hand([m.format(port=_port(root)) for m in entry.process], command_lines)
    )
    return {
        "tool": entry.tool,
        "name": entry.name or registry.by_id(entry.tool).name,
        "task": task_name(root, entry),
        "trigger": entry.trigger,
        "state": MISSING if task is None else (ON if task.enabled else OFF),
        "running": bool(task and task.running) or by_hand,
        "next_run": task.next_run if task else None,
        "last_run": task.last_run if task else None,
        "last_result": task.last_result if task else None,
        "when": task.when if task else None,
        "protected": entry.protected or None,
        "impact": entry.impact or None,
        "outside": outside_words(root, entry, task.when if task else None),
    }


def rows(root: Path, scheduler: Scheduler) -> list[dict[str, Any]]:
    """Every managed task's row, leaving out a missing one setup can't register here."""
    states = scheduler.states()
    # Read at most once, and only when a missing task asks.
    set_up = cache(lambda: detect.set_up_tools(root))
    # Read at most once, and only for a registered daemon that doesn't show as running.
    lines = cache(lambda: scheduler.command_lines())
    found = []
    for entry in entries_here():
        task = task_state(root, entry, states)
        if task is None and not _is_registrable(root, entry, set_up):
            continue
        ask = task is not None and not task.running and bool(entry.process)
        found.append(task_row(root, entry, task, lines() if ask else ()))
    return found


def check_autostart(root: Path, tool_id: str, scheduler: Scheduler) -> int:
    """Print a verify summary {words, fix, command} for the tool's task. Read only.

    For a tool's verify check (data/tools.json): exit 0 when the task is registered
    (on or off), 1 when it is missing. A registered task whose last run failed still
    passes, with that in `fix`: set up is one thing, healthy another. Never reads
    detect.py (a check run from detect would call itself).
    """
    entry = entry_for(tool_id)
    task = task_state(root, entry, scheduler.states())
    name = task_name(root, entry)
    if task is None:
        fix = f"Set it up with: setup autostart {tool_id} on"
        print(json.dumps({"words": f"task '{name}' is missing", "fix": fix, "command": None}))
        return EXIT_FAILED
    words = f"task '{name}' is {'on' if task.enabled else 'off'}"
    if task.next_run:
        words += f", next run {task.next_run[:16].replace('T', ' ')}"
    fix = None
    if task.last_result == "failed":
        status = f"uv run --project tools/{tool_id} --frozen --no-sync {tool_id} status"
        fix = f"Its last run failed: see `{status}`"
    print(json.dumps({"words": words, "fix": fix, "command": None}))
    return 0


def entry_for(tool_id: str) -> Autostart:
    """The autostart entry of `tool_id`. Raises KeyError naming the valid ids."""
    entries = entries_here()
    for entry in entries:
        if entry.tool == tool_id:
            return entry
    ids = ", ".join(e.tool for e in entries)
    raise KeyError(f"{tool_id!r} has no scheduled task; choose from: {ids}")


def _turn_off(name: str, task: TaskState | None, change: Change, scheduler: Scheduler) -> str:
    """Disable the task (and with --stop end it). Returns what happened, in words."""
    if task is None:
        return f"'{name}' isn't set up, so there is nothing to turn off."
    scheduler.disable(name)
    if change.stop:
        scheduler.stop(name)
        return f"Turned '{name}' off and stopped it."
    still = " It's still running; --stop ends it." if task.running else ""
    return f"Turned '{name}' off: it won't start on its own.{still}"


def _turn_on(root: Path, entry: Autostart, task: TaskState | None, deps: Deps) -> str | None:
    """Enable the task, or register a missing one. Returns words, or None when that failed."""
    name = task_name(root, entry)
    if task is None:
        if not _is_registrable(root, entry, lambda: detect.set_up_tools(root)):
            print(f"Set {entry.tool} up first: its task can't run until it is.", flush=True)
            return None
        return f"Set up '{name}' and turned it on." if deps.register(root, entry) else None
    deps.scheduler.enable(name)
    return f"Turned '{name}' on."


def set_autostart(root: Path, change: Change, deps: Deps) -> int:
    """Turn one tool's task on or off and print its row as JSON (with `messages`).

    Returns 0, or EXIT_FAILED when a missing task's tool isn't set up or registering failed.
    Raises KeyError for a tool with no task, RuntimeError when PowerShell fails.
    """
    entry = entry_for(change.tool)
    name = task_name(root, entry)
    task = task_state(root, entry, deps.scheduler.states())
    if change.turn_on:
        words = _turn_on(root, entry, task, deps)
    else:
        words = _turn_off(name, task, change, deps.scheduler)
    if words is None:
        print(json.dumps({"messages": [f"Couldn't set up '{name}': see the lines above."]}))
        return EXIT_FAILED
    task = task_state(root, entry, deps.scheduler.states())
    # Never a second run: a task already running is left as it is.
    if change.turn_on and change.start and task is not None and not task.running:
        deps.scheduler.start(name)
        words += " Started it now."
        task = task_state(root, entry, deps.scheduler.states())
    print(json.dumps({**task_row(root, entry, task), "messages": [words]}, indent=2))
    return 0


def list_autostart(root: Path, scheduler: Scheduler) -> int:
    """Print every managed task's row as a JSON array. Returns 0."""
    print(json.dumps(rows(root, scheduler), indent=2))
    return 0

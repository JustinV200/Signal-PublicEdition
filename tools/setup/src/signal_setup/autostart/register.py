"""Registers a missing autostart task the way setup does, without starting it now.

A registry tool's task registers through its own setup step (steps.run_step), so {port}
is filled, prereqs are checked and progress records the step as done. -RunNow is taken
off the step's command: `setup autostart --start` starts the task itself, and only when
asked. A tool setup doesn't list yet (rcs) registers through the entry's own `argv`.
"""

import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

from signal_setup import progress, registry
from signal_setup.registry import Autostart
from signal_setup.steps import NEEDS_INPUT, LogAsker, run_step

RUN_NOW_FLAG = "-RunNow"


def _without_run_now(argv: tuple[str, ...]) -> tuple[str, ...]:
    """`argv` without -RunNow (any case: PowerShell switches ignore it)."""
    return tuple(arg for arg in argv if arg.lower() != RUN_NOW_FLAG.lower())


def _run_argv(root: Path, argv: tuple[str, ...]) -> bool:
    """Run `argv` in the repo root, output straight through. True when it exits 0."""
    program = shutil.which(argv[0])
    if program is None:
        print(f"{argv[0]} isn't installed or isn't on PATH.", flush=True)
        return False
    print("$ " + " ".join(argv), flush=True)
    return subprocess.run([program, *argv[1:]], cwd=root).returncode == 0


def register_task(root: Path, entry: Autostart) -> bool:
    """Register `entry`'s task (not started). True when its register script succeeded."""
    if not entry.step:
        return _run_argv(root, _without_run_now(entry.argv))
    tool = registry.by_id(entry.tool)
    step = tool.step(entry.step)
    step = replace(step, argv=_without_run_now(step.argv))
    # Run on a copy, then save only this step's result onto the progress as it is now (as
    # cli/auto.py does): the setup window or a terminal may save while the script runs.
    ran_on = progress.load(root)
    status = run_step(root, tool, step, ran_on, LogAsker())
    if status != NEEDS_INPUT:
        fresh = progress.load(root)
        # The copy's record is the one a tool found already set up was taken on with.
        progress.adopt(fresh, tool.id, ran_on["tools"].get(tool.id))
        progress.set_step(fresh, tool.id, step.id, status)
        progress.save(root, fresh)
    return status == progress.DONE

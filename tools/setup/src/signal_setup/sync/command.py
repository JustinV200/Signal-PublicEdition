"""`setup sync <name>|--all`: bring a venv up to date with its uv.lock, and never stop anything.

Runs `uv sync --project <path> --frozen` and writes the marker (sync/marker.py). When files
are held (os error 32 on Windows) it changes nothing: it lists each holder, whether it's
Signal's, and the steps to free it (sync/plan.py). Setup itself is skipped, since syncing it
would replace the exe it runs from.
"""

import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from signal_setup import autostart
from signal_setup.sync import holders as holder_lookup
from signal_setup.sync import marker, plan, shim, targets

# What uv says when a running process holds a file it must replace (Windows, then Linux ETXTBSY).
HELD_TEXT = (
    "os error 32",
    "os error 26",
    "being used by another process",
    # A running exe on Windows ("Access is denied"), not a folder the user can't write.
    "failed to remove file",
)
EXIT_FAILED = 1


@dataclass
class Deps:
    """The outside world, so tests can fake it."""

    run_uv: Callable[[Path, list[str]], tuple[int, str]]
    processes: Callable[[], list[dict]] = holder_lookup.read_processes
    task_tools: Callable[[Path], frozenset[str]] = field(default=lambda root: frozenset())
    say: Callable[[str], None] = print


def run_uv(root: Path, argv: list[str]) -> tuple[int, str]:
    """Run uv in the repo root; (exit code, its output). Exit 127 when uv isn't found."""
    program = shutil.which(argv[0])
    if program is None:
        return 127, "uv isn't installed or isn't on PATH."
    result = subprocess.run([program, *argv[1:]], cwd=root, capture_output=True, text=True)
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def task_tools(root: Path) -> frozenset[str]:
    """Tools whose setup autostart task is enabled now (their daemon or the console's).

    A disabled task is left out: `setup autostart <tool> on --start` afterwards would turn
    on something the owner had turned off.
    """
    try:
        rows = autostart.command.rows(root, autostart.default_scheduler())
    except (KeyError, RuntimeError, OSError):
        return frozenset()
    return frozenset(r["tool"] for r in rows if r["state"] == autostart.command.ON)


def default_deps() -> Deps:
    """The real uv, process table and Task Scheduler (or systemd) lookups."""
    return Deps(run_uv=run_uv, task_tools=task_tools)


def _report_held(root: Path, name: str, project: Path, deps: Deps) -> None:
    """Say nothing was changed, who holds the venv, and the steps to free it."""
    tasks = deps.task_tools(root)
    processes = deps.processes()
    holders = holder_lookup.find_holders(project, root, processes, tasks)
    console_pids = holder_lookup.pids_under(root / "tools" / "console" / ".venv", processes)
    deps.say(f"{name}: files are held, so nothing was changed.")
    if not holders:
        deps.say("  Couldn't find the process holding them; close what uses this venv.")
    deps.say("\n".join(plan.describe(holders)))
    before, after = plan.free_steps(name, holders, console_pids, tasks)
    deps.say("To free them, in order:")
    deps.say("\n".join(f"  {n}. {step}" for n, step in enumerate(before, 1)))
    if after:
        deps.say("Afterwards, put things back:")
        deps.say("\n".join(f"  - {step}" for step in after))


def sync_one(root: Path, name: str, project: Path, deps: Deps) -> bool:
    """Sync one project; True when it is up to date (synced), False when held or failed."""
    argv = ["uv", "sync", "--project", str(project), "--frozen"]
    code, output = deps.run_uv(root, argv)
    if code == 0 and name == shim.SHIM_NAME and not shim.has_program(root):
        # uv goes by the package's metadata, so it doesn't miss a deleted program.
        code, output = deps.run_uv(root, [*argv, "--reinstall-package", shim.PACKAGE_NAME])
    if code == 0:
        marker.write_marker(project)
        deps.say(f"{name}: synced.")
        return True
    if any(text in output for text in HELD_TEXT):
        _report_held(root, name, project, deps)
        return False
    deps.say(f"{name}: uv sync failed (exit {code}).\n{output.strip()}")
    return False


def run_sync(root: Path, name: str | None, everything: bool, deps: Deps | None = None) -> int:
    """`setup sync`: one target or every target. Exit 0 all synced or skipped, 1 any held or failed.

    Raises KeyError for no target, both, or a name that isn't one (exit 2 in the CLI).
    """
    deps = deps or default_deps()
    known = targets.targets(root)
    if bool(name) == everything:
        raise KeyError("say a name or --all, not both")
    if name is not None and name not in known and name != targets.SETUP_NAME:
        raise KeyError(f"unknown sync target {name!r}; valid: {', '.join(sorted(known))}")
    chosen = list(known) if everything else [name]
    ok = True
    for each in chosen:
        if each == targets.SETUP_NAME:
            deps.say(targets.SKIP_SETUP_LINE)
        else:
            ok = sync_one(root, each, known[each], deps) and ok
    return 0 if ok else EXIT_FAILED

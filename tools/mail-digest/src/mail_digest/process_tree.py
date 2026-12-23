"""Killing a child process with everything under it, on Windows and Linux.

Used by child_env.py (helper CLIs), claude/launcher.py (claude itself) and
steps/background.py (which only needs NEW_GROUP). Windows uses `taskkill /T`; Linux
kills the child's process group, then any descendant that left it.
"""

import contextlib
import logging
import os
import signal
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)

# Keeps a child (and anything it starts) from opening a console window when the
# runner itself has none (the scheduled task runs pythonw).
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Popen arguments that give a child its own process group on Linux, so kill_tree can
# signal the group. It also keeps a terminal's Ctrl+C from reaching the child.
NEW_GROUP: dict = {} if sys.platform == "win32" else {"start_new_session": True}

# How long to wait for taskkill, and for the killed process to exit.
KILL_WAIT_S = 5
# taskkill's exit code when the process is already gone (nothing left to kill).
TASKKILL_NOT_FOUND = 128
# By full path, so a taskkill.exe in the cwd or on PATH can't stand in for it.
TASKKILL = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "taskkill.exe"


def kill_tree(name: str, process: subprocess.Popen) -> None:
    """Kill process and every process under it, then reap it without blocking on it.

    name labels it in the log. On Linux, process should have been started with
    NEW_GROUP. Never raises: a tree kill that fails is logged, and the process itself
    is still killed.
    """
    if sys.platform == "win32":
        _taskkill_tree(name, process.pid)
    else:
        _signal_tree(process.pid)
    process.kill()  # in case the tree kill didn't (a no-op if it's gone)
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(KILL_WAIT_S)


def _taskkill_tree(name: str, pid: int) -> None:
    """Windows: `taskkill /T /F` on pid; a failure is logged."""
    # taskkill /T finds the children by their parent's pid, so it runs first, while
    # that pid is still alive.
    taskkill = [str(TASKKILL), "/T", "/F", "/PID", str(pid)]
    try:
        subprocess.run(
            taskkill,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=KILL_WAIT_S,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        # Not found means it exited by itself just before the kill: not a problem.
        level = logging.DEBUG if error.returncode == TASKKILL_NOT_FOUND else logging.WARNING
        log.log(level, "taskkill couldn't end %s's process tree: %s", name, error)
    except (OSError, subprocess.SubprocessError) as error:
        log.warning("taskkill couldn't end %s's process tree: %s", name, error)


def _signal_tree(pid: int) -> None:
    """Linux: SIGKILL pid's process group and every descendant of pid."""
    # Listed first: once the parent dies, its children are reparented and can't be
    # found. The list is needed because some (Playwright's browser) start their own
    # session, outside the group.
    descendants = _descendants(pid)
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(pid, signal.SIGKILL)
    for descendant in descendants:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(descendant, signal.SIGKILL)


def _descendants(pid: int, proc: Path = Path("/proc")) -> list[int]:
    """Every process under pid, from the parent pids in /proc/<pid>/stat."""
    children: dict[int, list[int]] = {}
    for stat in proc.glob("[0-9]*/stat"):
        try:
            # "pid (name) state ppid ...", and the name may hold spaces and ")".
            fields = stat.read_text(errors="replace").rsplit(")", 1)[1].split()
            children.setdefault(int(fields[1]), []).append(int(stat.parent.name))
        except (OSError, ValueError, IndexError):
            continue  # it exited while being read
    found, parents = [], [pid]
    while parents:
        born = children.get(parents.pop(), [])
        found += born
        parents += born
    return found

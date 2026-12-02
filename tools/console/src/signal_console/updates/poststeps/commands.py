"""Run one post-step program and pass its output on a line at a time (blocking).

Post-steps run in a worker thread (the server) or the CLI's own thread, so this is
plain subprocess: stdout and stderr merged, no shell, no window, Claude session
variables removed (as the setup runner does for its async children). A step that
runs past STEP_TIMEOUT_S is killed with its whole process tree and counts as failed,
so a hung `npm ci` can't hold the update lock forever.
"""

import contextlib
import logging
import os
import shutil
import subprocess
import threading
from collections.abc import Callable
from pathlib import Path

import psutil

from signal_console.launch import CREATE_NO_WINDOW, clean_env
from signal_console.process_tree import kill_processes, owned_tree

# Exit code for a program that isn't installed, as a shell would give.
EXIT_NOT_FOUND = 127
# Exit code reported for a step killed at the timeout (as GNU timeout gives).
EXIT_TIMED_OUT = 124
# Generous for a cold `npm ci` or a large `uv sync` on a slow link; past it, it's hung.
STEP_TIMEOUT_S = 15 * 60
_CHILD_ENV = {"PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}

log = logging.getLogger(__name__)


def run_command(
    argv: list[str], cwd: Path, log_line: Callable[[str], None], timeout_s: float = STEP_TIMEOUT_S
) -> int:
    """Run `argv` in `cwd`, logging each output line, and return its exit code.

    The program is found on PATH first, so `npm` resolves to npm.cmd on Windows.
    Returns EXIT_NOT_FOUND when it isn't installed, EXIT_TIMED_OUT when it was killed
    after `timeout_s`.
    """
    program = shutil.which(argv[0])
    if program is None:
        log_line(f"{argv[0]} isn't installed or isn't on PATH")
        return EXIT_NOT_FOUND
    with subprocess.Popen(
        [program, *argv[1:]],
        cwd=cwd,
        env={**clean_env(os.environ), **_CHILD_ENV},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
    ) as process:
        timed_out = threading.Event()
        # Killing the tree closes its end of the pipe, which ends the read loop below.
        timer = threading.Timer(timeout_s, _kill_tree, (process, timed_out))
        timer.start()
        try:
            assert process.stdout is not None  # PIPE above
            for raw in process.stdout:
                log_line(raw.decode("utf-8", "replace").rstrip("\r\n"))
            code = process.wait()
        finally:
            timer.cancel()
    if timed_out.is_set():
        log_line(f"{argv[0]} ran past {timeout_s:.0f} s and was stopped.")
        return EXIT_TIMED_OUT
    return code


def _kill_tree(process: subprocess.Popen[bytes], timed_out: threading.Event) -> None:
    """Kill the step and everything it started (npm runs node under cmd.exe)."""
    timed_out.set()
    try:
        kill_processes(owned_tree(psutil.Process(process.pid), lambda _child: True))
    except psutil.NoSuchProcess:
        return  # It finished just as the timer fired.
    except psutil.Error:
        log.warning("couldn't kill timed-out step (pid %s)", process.pid, exc_info=True)
        with contextlib.suppress(OSError):
            process.kill()

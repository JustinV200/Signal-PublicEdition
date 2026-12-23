"""Background processes for the tool_command action: start, log, reap, and kill the whole tree.

A command starts from the repo root with no shell and its output in its own log file
(`<name>-<YYYYmmdd-HHMMSS>-<4 hex>.log`, so overlapping runs of one command never share a
file; the newest KEEP_LOGS per command are kept). A reaper thread waits for it and calls
`on_exit(returncode, timed_out)` when it ends; past the timeout it kills the process and
everything it started (`uv run` starts the tool's own process, which a plain kill of `uv`
would leave running): `taskkill /T /F` on Windows, the process group on POSIX.
"""

import logging
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from signal_scheduler.client import NO_WINDOW
from signal_scheduler.commands import child_env
from signal_scheduler.paths import REPO_ROOT

log = logging.getLogger(__name__)

KEEP_LOGS = 10
LOG_STAMP_FORMAT = "%Y%m%d-%H%M%S"
LOG_SUFFIX_HEX_BYTES = 4
TASKKILL_TIMEOUT_S = 30.0

# Called once when the process ends: (its exit code, True if it was killed for time).
OnExit = Callable[[int, bool], None]


def new_log_file(log_dir: Path, name: str, now: datetime) -> Path:
    """A fresh log file path for one run of command `name`, pruning its oldest logs.

    Raises:
        OSError: The log folder couldn't be made.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(re.escape(name) + r"-\d{8}-\d{6}-[0-9a-f]+\.log")
    # The stamp sorts by time, so the oldest come first.
    old = sorted(path for path in log_dir.iterdir() if pattern.fullmatch(path.name))
    for path in old[: max(0, len(old) - (KEEP_LOGS - 1))]:
        path.unlink(missing_ok=True)
    suffix = secrets.token_hex(LOG_SUFFIX_HEX_BYTES)
    return log_dir / f"{name}-{now.strftime(LOG_STAMP_FORMAT)}-{suffix}.log"


def start_process(argv: list[str], log_file: Path, timeout_s: float, on_exit: OnExit) -> int:
    """Start `argv` from the repo root in the background and return its pid.

    Raises:
        OSError, ValueError: It couldn't start (no uv, a NUL in an argv word).
    """
    with open(log_file, "wb") as output:
        process = subprocess.Popen(  # noqa: S603 - an argv, no shell
            argv,
            cwd=REPO_ROOT,
            env=child_env(),
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=NO_WINDOW,
            # Its own process group on POSIX, so a timeout can kill everything it started.
            start_new_session=sys.platform != "win32",
        )
    reaper = threading.Thread(
        target=_reap, args=(process, log_file.name, timeout_s, on_exit), daemon=True
    )
    reaper.start()
    return process.pid


def _reap(process: subprocess.Popen, name: str, timeout_s: float, on_exit: OnExit) -> None:
    """Wait for the process (so it never lingers as a zombie), killing its tree past the
    timeout, then report how it ended."""
    timed_out = False
    try:
        process.wait(timeout_s)
    except subprocess.TimeoutExpired:
        log.warning("command %s ran over %g s; killing it and its children", name, timeout_s)
        timed_out = True
        kill_tree(process)
        process.wait()
    try:
        on_exit(process.returncode, timed_out)
    except Exception:
        # The reaper is a bare thread: a failing report would vanish without this.
        log.exception("couldn't report how command %s ended", name)


def kill_tree(process: subprocess.Popen) -> None:
    """Kill the process and every process it started."""
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                capture_output=True,
                creationflags=NO_WINDOW,
                timeout=TASKKILL_TIMEOUT_S,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            log.warning("taskkill failed (%s); killing only the top process", error)
        process.kill()  # No-op if taskkill already ended it.
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except OSError:
        process.kill()

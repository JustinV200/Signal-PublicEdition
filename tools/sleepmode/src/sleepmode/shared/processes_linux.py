"""Processes by pid on Linux, through /proc: alive, when started, and ending one safely.

The same functions as sleepmode.shared.processes (Windows). A pid plus its start time
names one process, since a reused pid comes with a new start time.
"""

import logging
import os
import signal
from pathlib import Path

log = logging.getLogger(__name__)

PROC = Path("/proc")
# Positions after the ")" that closes the command name: state is field 3 of
# /proc/<pid>/stat and the start time (clock ticks since boot) is field 22.
_STATE = 0
_START_TIME = 19
_ZOMBIE_STATES = ("Z", "X")


def is_process_alive(pid: int, created: int | None = None) -> bool:
    """True if a process with this id is running (a zombie isn't).

    Args:
        pid: The process id.
        created: Its recorded start time (process_creation_time). If given, a process
            that started at another time (a reused pid) doesn't count.
    """
    fields = _stat_fields(pid)
    if fields is None or fields[_STATE] in _ZOMBIE_STATES:
        return False
    return created is None or int(fields[_START_TIME]) == created


def process_creation_time(pid: int) -> int:
    """When the process started, in clock ticks since boot.

    Raises:
        OSError: There's no such process.
    """
    fields = _stat_fields(pid)
    if fields is None:
        raise ProcessLookupError(f"no process {pid}")
    return int(fields[_START_TIME])


def end_process(pid: int, created: int | None) -> None:
    """SIGKILL the pid if it's still the recorded keeper, logging the outcome.

    Args:
        pid: The keeper's recorded pid.
        created: Its recorded start time; None means it's never ended.
    """
    if created is None:
        log.warning("keeper %d is still running, but its start time isn't known; leaving it", pid)
        return
    if not is_process_alive(pid, created):
        log.warning("pid %d is now another process, not the keeper; leaving it", pid)
        return
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError as error:
        log.warning("couldn't end keeper %d: %s", pid, error)
        return
    log.warning("keeper %d was still running after the wake; ended it", pid)


def _stat_fields(pid: int) -> list[str] | None:
    """The fields of /proc/<pid>/stat after the command name, or None if there's no process.

    The name is in parentheses and may hold spaces and ")", so split after the last one.
    """
    try:
        text = (PROC / str(pid) / "stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return text.rsplit(")", 1)[-1].split()

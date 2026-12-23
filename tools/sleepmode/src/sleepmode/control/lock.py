"""state_lock: the one lock around sleep, wake and wake-time changes, across processes.

A file lock (flock on Linux, one locked byte on Windows) on sleepmode.lock beside the
state file. The OS drops it when the holder dies, and children don't inherit the handle.
The file is never deleted. It never raises: the block is told how it went, because a wake
that can't have the lock goes ahead without it (after keeping the screens on while it
waits) while the other commands refuse.
"""

import errno
import logging
import os
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

log = logging.getLogger(__name__)

# What the with block gets.
LOCKED = "locked"
BUSY = "busy"  # someone else held it for the whole wait
UNUSABLE = "unusable"  # the file can't be opened or locked at all
GAVE_UP = "gave-up"  # give_up said the wait is pointless

# Why sleep and the wake-time changes refuse.
REFUSALS = {
    BUSY: "sleep mode is still finishing an earlier change; try again in a minute",
    UNUSABLE: "sleep mode's lock file can't be used; see .state/sleepmode.log",
}

_RETRY_S = 0.1
_OPEN_RETRY_S = 2.0  # antivirus can block the open briefly

if sys.platform == "win32":
    import msvcrt

    _HELD_ERRNO = errno.EACCES

    def _try_lock(fd: int) -> None:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

    def _unlock(fd: int) -> None:
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    _HELD_ERRNO = errno.EAGAIN

    def _try_lock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def state_lock(
    path: Path, timeout_s: float, give_up: Callable[[], bool] | None = None
) -> Iterator[str]:
    """Wait up to timeout_s for the lock, and hold it for the with block if it came.

    Args:
        path: The lock file (made if missing).
        timeout_s: How long to wait while another process or thread holds it.
        give_up: Asked before each retry; True stops the wait.

    Yields:
        LOCKED (held until the block ends), BUSY, UNUSABLE or GAVE_UP.
    """
    fd = _open(path)
    if fd is None:
        yield UNUSABLE
        return
    try:
        outcome = _wait(fd, timeout_s, give_up)
        try:
            yield outcome
        finally:
            if outcome == LOCKED:
                _unlock(fd)
    finally:
        os.close(fd)


def _open(path: Path) -> int | None:
    deadline = time.monotonic() + _OPEN_RETRY_S
    while True:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            return os.open(path, os.O_RDWR | os.O_CREAT)
        except OSError as error:
            if time.monotonic() >= deadline:
                log.warning("can't open the lock file %s: %s", path, error)
                return None
        time.sleep(_RETRY_S)


def _wait(fd: int, timeout_s: float, give_up: Callable[[], bool] | None) -> str:
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            _try_lock(fd)
            return LOCKED
        except OSError as error:
            if error.errno != _HELD_ERRNO:  # only this one means "held"
                log.warning("can't use the lock file: %s", error)
                return UNUSABLE
        if give_up is not None and give_up():
            return GAVE_UP
        if time.monotonic() >= deadline:
            return BUSY
        time.sleep(_RETRY_S)

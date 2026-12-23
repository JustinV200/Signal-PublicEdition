"""hold_daemon_lock: one trading-desk daemon per state dir.

Two daemons would run the same books twice (double decisions, double exits). Copied from
analysis-chamber's daemon/process.py (standalone-tools rule): an exclusive lock on
STATE_DIR/daemon.lock (msvcrt on Windows, fcntl.flock on POSIX), held for the daemon's life;
the OS drops it if the process dies.
"""

import sys
from pathlib import Path
from typing import BinaryIO

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

LOCK_FILE_NAME = "daemon.lock"


class DaemonRunningError(RuntimeError):
    """Another daemon holds the lock."""


def _try_lock(handle: BinaryIO) -> None:
    """Take the exclusive lock without waiting; raises OSError if it is held."""
    if sys.platform == "win32":
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(handle: BinaryIO) -> None:
    """Drop the lock taken by _try_lock."""
    if sys.platform == "win32":
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def hold_daemon_lock(state_dir: Path) -> BinaryIO:
    """Take the daemon lock; keep the returned file open for the daemon's lifetime.

    Raises:
        DaemonRunningError: Another daemon holds it.
    """
    state_dir.mkdir(parents=True, exist_ok=True)
    handle = open(state_dir / LOCK_FILE_NAME, "a+b")  # noqa: SIM115 (held past this call)
    try:
        _try_lock(handle)
    except OSError as error:
        handle.close()
        raise DaemonRunningError("a trading-desk daemon is already running") from error
    return handle


def release_daemon_lock(handle: BinaryIO) -> None:
    """Free the lock taken by hold_daemon_lock."""
    _unlock(handle)
    handle.close()

"""hold_daemon_lock: one trading-desk daemon per state dir.

Two daemons would run the same books twice (double decisions, double exits). Copied from
analysis-chamber's daemon/process.py (standalone-tools rule): an exclusive msvcrt lock on
STATE_DIR/daemon.lock, held for the daemon's life; Windows drops it if the process dies.
"""

import msvcrt
from pathlib import Path
from typing import BinaryIO

LOCK_FILE_NAME = "daemon.lock"


class DaemonRunningError(RuntimeError):
    """Another daemon holds the lock."""


def hold_daemon_lock(state_dir: Path) -> BinaryIO:
    """Take the daemon lock; keep the returned file open for the daemon's lifetime.

    Raises:
        DaemonRunningError: Another daemon holds it.
    """
    state_dir.mkdir(parents=True, exist_ok=True)
    handle = open(state_dir / LOCK_FILE_NAME, "a+b")  # noqa: SIM115 (held past this call)
    try:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError as error:
        handle.close()
        raise DaemonRunningError("a trading-desk daemon is already running") from error
    return handle


def release_daemon_lock(handle: BinaryIO) -> None:
    """Free the lock taken by hold_daemon_lock."""
    handle.seek(0)
    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    handle.close()

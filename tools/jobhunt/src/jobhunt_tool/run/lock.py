"""The run lock (.logs/run.lock), so only one run goes at a time on this PC."""

import os
import sys
import time
from pathlib import Path

RETRY_S = 0.1


def take_run_lock(path: Path, wait_s: float = 2.0) -> int | None:
    """The locked file descriptor, or None when another run holds it. Linux only.

    Tried for `wait_s`, so a status check that holds it for a moment never makes a run skip
    itself. The lock is freed when this process ends, however it ends.
    """
    import fcntl

    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    deadline = time.monotonic() + wait_s
    while True:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return descriptor
        except BlockingIOError:
            if time.monotonic() >= deadline:
                os.close(descriptor)
                return None
            time.sleep(RETRY_S)


def is_locked(path: Path, platform: str = sys.platform) -> bool:
    """True while a run holds the lock. Never creates the file."""
    if not path.exists():
        return False
    if platform == "win32":
        # run.ps1 opens it with no sharing, so opening it for writing fails while it runs.
        try:
            with path.open("r+b"):
                return False
        except PermissionError:
            return True
    import fcntl

    with path.open("rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False

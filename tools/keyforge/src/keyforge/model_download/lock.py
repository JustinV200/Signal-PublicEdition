"""A lock file beside a .part file, so two downloads of the same file can't run at once.

The running download touches it as bytes arrive; one not touched for STALE_SECONDS (a
crashed run) is ignored and taken over.
"""

import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# Longer than the network timeout, so a slow but live download is never called stale.
STALE_SECONDS = 120
LOCK_SUFFIX = ".lock"


class AlreadyRunning(Exception):
    """Another download of this file is running right now."""


def touch(lock: Path) -> None:
    """Mark the lock as alive."""
    os.utime(lock)


@contextmanager
def download_lock(part: Path) -> Iterator[Path]:
    """Hold `<part>.lock` for the block; raises AlreadyRunning if a live one exists."""
    lock = part.with_name(part.name + LOCK_SUFFIX)
    for _attempt in range(2):
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            try:
                age = time.time() - lock.stat().st_mtime
            except FileNotFoundError:
                continue
            if age < STALE_SECONDS:
                raise AlreadyRunning from None
            lock.unlink(missing_ok=True)  # stale: the run that held it died
    else:
        raise AlreadyRunning
    try:
        yield lock
    finally:
        lock.unlink(missing_ok=True)

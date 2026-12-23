"""file_lock: an OS file lock with a bounded wait, for the daemon's lock and the restore hold.

A copy of tools/scheduler's store/lock.py (tools stay standalone). It sits at the top of the
package so store/ can use it without importing the daemon.

It locks byte 0 of a lock file (msvcrt on Windows, fcntl.flock on POSIX). The OS drops the
lock if the holder dies, so a crashed writer never leaves a stale lock behind.
"""

import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

DEFAULT_WAIT_S = 2.0
POLL_S = 0.02


class LockTimeoutError(TimeoutError):
    """Another writer held the lock for longer than the caller would wait."""


@contextmanager
def file_lock(lock_file: Path, wait_s: float = DEFAULT_WAIT_S) -> Iterator[None]:
    """Hold an exclusive lock on `lock_file` for the `with` block, waiting up to `wait_s`.

    Raises:
        LockTimeoutError: Still held by another writer after `wait_s`.
        OSError: The lock file couldn't be opened.
    """
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_file, "a+b") as handle:
        _acquire(handle, lock_file, wait_s)
        try:
            yield
        finally:
            _unlock(handle)


def _acquire(handle: BinaryIO, lock_file: Path, wait_s: float) -> None:
    deadline = time.monotonic() + wait_s
    while True:
        try:
            _try_lock(handle)
            return
        except OSError:
            if time.monotonic() >= deadline:
                raise LockTimeoutError(f"{lock_file} was held for over {wait_s} s") from None
            time.sleep(POLL_S)


def _try_lock(handle: BinaryIO) -> None:
    if sys.platform == "win32":
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(handle: BinaryIO) -> None:
    if sys.platform == "win32":
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

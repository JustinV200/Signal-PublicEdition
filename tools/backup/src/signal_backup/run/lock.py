"""A lock that is taken at once or not at all, on byte 0 of a file.

Used for `backup.lock`: one run or restore at a time. The OS drops it if the holder dies.
"""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


@contextmanager
def try_lock(lock_file: Path) -> Iterator[bool]:
    """Hold `lock_file` for the block if it's free.

    Yields:
        Whether we got it; the block runs either way.

    Raises:
        OSError: The lock file couldn't be opened.
    """
    with lock_file.open("a+b") as handle:
        is_mine = _lock(handle)
        try:
            yield is_mine
        finally:
            if is_mine:
                _unlock(handle)


def _lock(handle: BinaryIO) -> bool:
    try:
        if sys.platform == "win32":
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock(handle: BinaryIO) -> None:
    if sys.platform == "win32":
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

"""One vault change at a time: an exclusive file lock for `vault dialog` and the terminal commands.

Without it two writers could each load store.json and the second save would
drop the first one's login.
"""

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from vault.private_files import make_private_dir, private_opener

BUSY_MESSAGE = "another vault window or command is open"

if sys.platform == "win32":
    import msvcrt

    def _try_lock(descriptor: int) -> None:
        msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)

    def _unlock(descriptor: int) -> None:
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _try_lock(descriptor: int) -> None:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(descriptor: int) -> None:
        fcntl.flock(descriptor, fcntl.LOCK_UN)


class DialogBusy(Exception):
    """Another vault window or command holds the lock."""


@contextmanager
def dialog_lock(path: Path) -> Iterator[None]:
    """Hold an exclusive non-blocking lock on `path` (created if missing) for the block.

    The OS drops it if the process dies.

    Raises:
        DialogBusy: The lock is already held.
    """
    make_private_dir(path.parent)
    descriptor = private_opener(path, os.O_RDWR | os.O_CREAT)
    try:
        _try_lock(descriptor)
    except OSError:
        os.close(descriptor)
        raise DialogBusy(BUSY_MESSAGE) from None
    try:
        yield
    finally:
        _unlock(descriptor)
        os.close(descriptor)

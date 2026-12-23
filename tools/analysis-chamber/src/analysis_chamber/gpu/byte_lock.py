"""One-byte advisory file lock, msvcrt on Windows and fcntl on POSIX.

Part of analysis_chamber.gpu. Shared by the GPU lock and the daemon lock. The OS drops the
lock if the holder dies. Each call needs an open binary file; both raise OSError when the
lock is held by someone else (try_lock only).
"""

from __future__ import annotations

import sys
from typing import BinaryIO

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


def try_lock(handle: BinaryIO) -> None:
    """Take the exclusive lock without waiting. Raises OSError if another holder has it."""
    handle.seek(0)
    if sys.platform == "win32":
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def unlock(handle: BinaryIO) -> None:
    """Free a lock taken by try_lock."""
    handle.seek(0)
    if sys.platform == "win32":
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

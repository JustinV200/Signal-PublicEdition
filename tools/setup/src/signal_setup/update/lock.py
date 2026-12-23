"""The main checkout's lock, so an update and a landing or life sync never interleave.

tools/sessions (repos/life_sync/lock.py) takes the same file,
`<repo>/.git/signal-main-checkout.lock`: created exclusively, holding "<pid> <time>",
and taken over when older than STALE_LOCK_S. This one also takes over at once
when that process is gone, so a killed update can be followed by another.
Tools stay standalone, so this follows those rules without importing them.
"""

import contextlib
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from signal_setup.update.deps import LOCK_NAME, UpdateError

STALE_LOCK_S = 600.0
PROC = Path("/proc")


def _try_create(lock: Path) -> bool:
    """Create the lock file exclusively; False when it already exists."""
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except (FileExistsError, PermissionError):
        return False
    with os.fdopen(descriptor, "w", encoding="ascii") as handle:
        handle.write(f"{os.getpid()} {int(time.time())}")
    return True


def _is_gone(holder: str) -> bool:
    """Whether the process named in a lock has ended. False when that can't be told."""
    pid = holder.partition(" ")[0]
    return PROC.is_dir() and pid.isdecimal() and not (PROC / pid).exists()


def _remove_if_stale(lock: Path) -> None:
    try:
        is_old = time.time() - lock.stat().st_mtime > STALE_LOCK_S
        if is_old or _is_gone(lock.read_text(encoding="ascii", errors="replace")):
            lock.unlink()
    except OSError:
        pass  # Gone already, or just taken by someone else: the next try decides.


@contextmanager
def checkout_lock(root: Path) -> Iterator[None]:
    """Hold the main checkout's lock for the block.

    Raises:
        UpdateError: Another update, landing or life sync holds it.
    """
    lock = root / ".git" / LOCK_NAME
    if not _try_create(lock):
        _remove_if_stale(lock)
        if not _try_create(lock):
            raise UpdateError(
                "another update, landing or life sync is working on this checkout "
                f"({lock} exists). Wait for it to finish, then run this again."
            )
    try:
        yield
    finally:
        # One that ran past STALE_LOCK_S may have lost it: another's stays.
        with contextlib.suppress(OSError):
            if lock.read_text(encoding="ascii").startswith(f"{os.getpid()} "):
                lock.unlink()

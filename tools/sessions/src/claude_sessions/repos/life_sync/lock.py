"""main_checkout_lock: orders the life sync and `sessions land` on the main checkout.

Git's own index.lock stays the last guard against outside writers (the job
runner, hand-started sessions); this lock only keeps our two writers from
interleaving their commit and merge steps.
"""

import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

LOCK_NAME = "signal-main-checkout.lock"
STALE_LOCK_S = 600.0
POLL_S = 0.5


class LockBusy(RuntimeError):
    """Another process holds the main checkout's lock."""


def _try_create(lock: Path) -> bool:
    """Create the lock file exclusively; False when it already exists."""
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except (FileExistsError, PermissionError):
        # Windows reports a lock file another process is deleting as PermissionError.
        return False
    with os.fdopen(descriptor, "w", encoding="ascii") as handle:
        handle.write(f"{os.getpid()} {int(time.time())}")
    return True


def _remove_if_stale(lock: Path) -> None:
    """Delete a lock whose holder crashed (older than STALE_LOCK_S)."""
    try:
        if time.time() - lock.stat().st_mtime > STALE_LOCK_S:
            lock.unlink()
    except OSError:
        pass  # Gone already, or just taken by someone else: the next try decides.


@contextmanager
def main_checkout_lock(repo: Path, wait_s: float) -> Iterator[None]:
    """Hold `<repo>/.git/signal-main-checkout.lock` for the block.

    Args:
        repo: The main checkout (its .git must be a folder).
        wait_s: How long to wait for a busy lock (0 tries once).

    Raises:
        LockBusy: The lock wasn't free within wait_s.
    """
    lock = repo / ".git" / LOCK_NAME
    deadline = time.monotonic() + wait_s
    while not _try_create(lock):
        _remove_if_stale(lock)
        if _try_create(lock):
            break
        if time.monotonic() >= deadline:
            raise LockBusy(f"{lock} is held by another process")
        time.sleep(POLL_S)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)

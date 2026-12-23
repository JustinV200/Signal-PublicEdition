"""The temporary folders of asks: make, delete, and sweep what a crash left.

Part of code/ask/tree. They sit in the system temp folder, not the state folder: sessions denies
its agents every path under `.state`. The name carries a hash of our state folder, so an install
only ever deletes its own.
"""

import contextlib
import hashlib
import logging
import os
import shutil
import stat
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from signal_rooms.files import is_link_or_reparse

logger = logging.getLogger(__name__)

REMOVE_TIMEOUT_S = 30.0
RETRY_S = 0.5
_HASH_CHARS = 8


def folder_prefix(state_dir: Path) -> str:
    """The name prefix of this install's ask folders."""
    digest = hashlib.sha256(str(state_dir.resolve()).encode("utf-8")).hexdigest()
    return f"signal-rooms-ask-{digest[:_HASH_CHARS]}-"


def new_folder(state_dir: Path) -> Path:
    """A new private folder for one ask (resolved, so it can be an agent's confinement root)."""
    return Path(tempfile.mkdtemp(prefix=folder_prefix(state_dir))).resolve()


def _unlock_and_retry(function: Callable[[str], object], path: str, _error: BaseException) -> None:
    """rmtree's error hook: Windows won't delete a read-only file. What still fails is left."""
    with contextlib.suppress(OSError):
        os.chmod(path, stat.S_IRWXU)
        function(path)


def remove_folder(path: Path, timeout_s: float = REMOVE_TIMEOUT_S) -> bool:
    """Delete the folder, retrying while something holds it (an agent's working folder).

    Every file that can be deleted goes on the first pass, even when a folder can't.

    Returns:
        False when something is still there; the next sweep takes it.
    """
    deadline = time.monotonic() + timeout_s
    while True:
        shutil.rmtree(path, onexc=_unlock_and_retry)
        if not os.path.lexists(path):
            return True
        if time.monotonic() >= deadline:
            logger.warning("ask: couldn't delete %s yet", path)
            return False
        time.sleep(RETRY_S)


def sweep_old(state_dir: Path) -> None:
    """Delete this install's leftover ask folders. Links are never followed or removed."""
    prefix = folder_prefix(state_dir)
    for path in Path(tempfile.gettempdir()).glob(f"{prefix}*"):
        try:
            info = os.lstat(path)
        except OSError:
            continue  # gone already
        if stat.S_ISDIR(info.st_mode) and not is_link_or_reparse(info):
            remove_folder(path.resolve(), 0)

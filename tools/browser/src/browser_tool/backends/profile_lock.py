"""Whether a browser has the profile open, and getting a Linux profile ready for launch.

Chromium marks an open profile with `lockfile` on Windows, and on Linux with
`SingletonLock`, a dangling symlink to "<host>-<pid>".
"""

import os
import socket
import sys
from pathlib import Path

from browser_tool.backends.types import BackendError

WINDOWS_LOCKFILE = "lockfile"
LINUX_LOCK_LINK = "SingletonLock"
OWNER_ONLY_DIR_MODE = 0o700
PROFILE_IN_USE = "the browser profile is already open in another window; close it and try again"


def is_profile_locked(profile_dir: Path) -> bool:
    """True if a browser has `profile_dir` open.

    On Linux only a live process whose command line names the profile counts, so a
    killed browser's stale lock (or a missing or malformed one) doesn't.
    """
    if sys.platform == "win32":
        return (profile_dir / WINDOWS_LOCKFILE).exists()
    owner = _lock_owner(profile_dir)
    if owner is None:
        return False
    try:
        command = Path(f"/proc/{owner[1]}/cmdline").read_bytes()
    except OSError:
        return False
    return os.fsencode(profile_dir.name) in command


def prepare_linux_profile(profile_dir: Path) -> None:
    """Make the profile owner-only, refuse one in use, and clear another host's dead lock.

    Chromium recovers from a dead lock of this host by itself, but one that names
    another host name (the PC was renamed, or the folder copied) blocks every launch.

    Raises:
        BackendError: PROFILE_IN_USE.
        OSError: The folder can't be changed.
    """
    profile_dir.chmod(OWNER_ONLY_DIR_MODE)
    if is_profile_locked(profile_dir):
        raise BackendError(PROFILE_IN_USE)
    owner = _lock_owner(profile_dir)
    if owner is not None and owner[0] != socket.gethostname():
        (profile_dir / LINUX_LOCK_LINK).unlink(missing_ok=True)


def _lock_owner(profile_dir: Path) -> tuple[str, int] | None:
    """(host, pid) from the lock link, or None when there's no link of that shape.

    readlink, never exists(): the link's target is no file.
    """
    try:
        target = os.readlink(profile_dir / LINUX_LOCK_LINK)
    except OSError:
        return None
    host, _, pid = target.rpartition("-")
    if not host or not (pid.isascii() and pid.isdigit()):
        return None
    return host, int(pid)

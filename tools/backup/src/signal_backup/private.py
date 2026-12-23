"""Folders only this user can read: the state folder, staging and restores hold plain secrets.

The icacls call is the one in tools/rooms (owner_only.py), with inheritance so files made
inside get it too; tools never import each other.
"""

import getpass
import os
from pathlib import Path

from signal_backup import proc
from signal_backup.errors import BackupError

OWNER_ONLY_DIR_MODE = 0o700
ICACLS_TIMEOUT_S = 60.0


def make_private_dir(path: Path) -> None:
    """Make `path` if it's missing and limit it to the current user.

    Raises:
        BackupError: It couldn't be made or restricted.
    """
    try:
        path.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            path.chmod(OWNER_ONLY_DIR_MODE)
            return
    except OSError as error:
        raise BackupError(f"couldn't make {path} private: {error}") from error
    _restrict_on_windows(path)


def _restrict_on_windows(path: Path) -> None:
    """Drop inherited entries and grant full control to this user alone."""
    user = getpass.getuser()
    domain = os.environ.get("USERDOMAIN")
    account = f"{domain}\\{user}" if domain else user
    icacls = str(Path(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "icacls.exe"))
    command = [icacls, str(path), "/inheritance:r", "/grant:r", f"{account}:(OI)(CI)F"]
    done = proc.run_program(command, timeout_s=ICACLS_TIMEOUT_S)
    if done.code != 0:
        raise BackupError(f"couldn't make {path} private: {(done.out + done.err).strip()}")

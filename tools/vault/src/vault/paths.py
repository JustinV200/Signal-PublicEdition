"""Default locations of the vault's data files.

They live in %LOCALAPPDATA%\\signal-vault on Windows and in
$XDG_DATA_HOME/signal-vault (normally ~/.local/share/signal-vault) elsewhere,
outside the repo, so they can never be committed. Tests and the CLI pass
explicit paths instead.
"""

import os
import sys
from pathlib import Path

DATA_DIR_NAME = "signal-vault"
STORE_FILE_NAME = "store.json"
AUDIT_FILE_NAME = "audit.jsonl"
LOCK_FILE_NAME = "dialog.lock"
LOCAL_APPDATA_VAR = "LOCALAPPDATA"
XDG_DATA_HOME_VAR = "XDG_DATA_HOME"


def default_data_dir() -> Path:
    """Return the vault's folder for this platform.

    Raises:
        RuntimeError: On Windows, LOCALAPPDATA is not set (not a normal session).
    """
    if sys.platform != "win32":
        # The XDG spec says to ignore a relative value.
        xdg = os.environ.get(XDG_DATA_HOME_VAR, "")
        root = Path(xdg) if Path(xdg).is_absolute() else Path.home() / ".local" / "share"
        return root / DATA_DIR_NAME
    base = os.environ.get(LOCAL_APPDATA_VAR)
    if not base:
        raise RuntimeError(
            f"{LOCAL_APPDATA_VAR} is not set; the vault needs a Windows user profile"
        )
    return Path(base) / DATA_DIR_NAME


def default_store_path() -> Path:
    """Return the path of the encrypted credential store."""
    return default_data_dir() / STORE_FILE_NAME


def default_lock_path() -> Path:
    """Return the path of the file lock that allows one vault window at a time."""
    return default_data_dir() / LOCK_FILE_NAME


def default_audit_path() -> Path:
    """Return the path of the append-only audit log."""
    return default_data_dir() / AUDIT_FILE_NAME

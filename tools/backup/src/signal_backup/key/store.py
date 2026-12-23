"""The repo's key: an owner-only file in .state. It protects the off-PC copy only.

A key is never made while a repo exists: a new one would open nothing.
"""

import base64
import os
import re
import secrets
import tempfile
from pathlib import Path

from signal_backup.errors import BackupError, KeyMissing
from signal_backup.paths import BackupPaths
from signal_backup.private import make_private_dir

KEY_BYTES = 20  # 32 base32 characters
_KEY = re.compile(r"[A-Z2-7]{32}")
_GROUP = 4
MISSING_WORDS = (
    "The backup key is missing from this PC. Type your copy in with `backup key enter`. "
    "Without the key nobody can open this backup."
)


def normalize_key(typed: str) -> str | None:
    """The key as stored, ignoring case, spaces and dashes; None if it isn't one."""
    key = re.sub(r"[\s-]", "", typed).upper()
    return key if _KEY.fullmatch(key) else None


def format_key(key: str) -> str:
    """8 groups of 4, for reading off the screen."""
    return " ".join(key[start : start + _GROUP] for start in range(0, len(key), _GROUP))


def read_key(paths: BackupPaths) -> str:
    """The stored key.

    Raises:
        KeyMissing: There's no key file.
        BackupError: It can't be read or isn't a key.
    """
    try:
        key = normalize_key(paths.key_file.read_text(encoding="ascii"))
    except FileNotFoundError as error:
        raise KeyMissing(MISSING_WORDS) from error
    except (OSError, ValueError) as error:
        raise BackupError(f"the backup key file can't be read: {error}") from error
    if key is None:
        raise BackupError("the backup key file doesn't hold a key; type it in again")
    return key


def ensure_key(paths: BackupPaths) -> Path:
    """The key file, made now if there is neither a key nor a repo.

    Raises:
        KeyMissing: There's a repo but no key.
    """
    if paths.key_file.exists():
        return paths.key_file
    if (paths.repo / "config").exists():
        raise KeyMissing(MISSING_WORDS)
    save_key(paths, base64.b32encode(secrets.token_bytes(KEY_BYTES)).decode("ascii"))
    return paths.key_file


def save_key(paths: BackupPaths, key: str) -> None:
    """Write the key file, readable by this user only.

    Raises:
        BackupError: It couldn't be written.
    """
    make_private_dir(paths.state_dir)
    try:
        # mkstemp makes it 0600.
        descriptor, temp = tempfile.mkstemp(dir=paths.state_dir, suffix=".key")
        with os.fdopen(descriptor, "w", encoding="ascii") as file:
            file.write(key)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, paths.key_file)
    except OSError as error:
        raise BackupError(f"the backup key couldn't be saved: {error}") from error

"""status.json (the contract the brief reads) and the run's other small state files."""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from signal_jsonstate import StateFileError, read_json_object, state_lock, write_json_atomic

from signal_backup.errors import BackupError
from signal_backup.paths import BackupPaths
from signal_backup.private import make_private_dir

STATUS_VERSION = 1
_NEW_STATUS = {
    "v": STATUS_VERSION,
    "set_up_at": None,
    "last_good_at": None,
    "last_partial_at": None,
    "last_try_at": None,
    "last_error": "",
    "warnings": [],
    "key_copied": False,
    "target": "",
}


def read_status(paths: BackupPaths) -> dict[str, Any]:
    """The status, with every field; defaults for what a missing or broken file doesn't say.

    Raises:
        BackupError: The file is there and can't be read.
    """
    return {**_NEW_STATUS, **read_state(paths.status_file)}


def update_status(paths: BackupPaths, **changes: Any) -> None:
    """Change some fields and keep the rest, `key_copied` among them.

    Raises:
        BackupError: It couldn't be read or written.
    """
    if not paths.state_dir.is_dir():
        make_private_dir(paths.state_dir)
    try:
        with state_lock(paths.status_lock):
            write_json_atomic(paths.status_file, {**read_status(paths), **changes})
    except StateFileError as error:
        raise BackupError(f"couldn't write the backup status: {error}") from error


def read_state(path: Path) -> dict[str, Any]:
    """A state file's object; {} when it's missing or not JSON.

    Raises:
        BackupError: It's there and can't be read.
    """
    try:
        return read_json_object(path)
    except StateFileError as error:
        raise BackupError(str(error)) from error


def write_durably(path: Path, data: Any) -> None:
    """Write JSON so that it's on the disk, whole, when this returns.

    Raises:
        BackupError: It couldn't be written.
    """
    try:
        descriptor, temp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                json.dump(data, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp, path)
        finally:
            Path(temp).unlink(missing_ok=True)
    except OSError as error:
        raise BackupError(f"couldn't write {path.name}: {error}") from error

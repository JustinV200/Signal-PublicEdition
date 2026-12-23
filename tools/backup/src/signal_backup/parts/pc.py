"""This PC and user, as one short id that survives a rename."""

import hashlib
import sys
from pathlib import Path

from signal_backup.errors import BackupError
from signal_backup.paths import default_paths

_MACHINE_ID_FILE = Path("/etc/machine-id")
_ID_LENGTH = 16


def pc_id(home: Path | None = None) -> str:
    """16 hex characters for this machine and home folder.

    Args:
        home: The home folder; the current one by default.

    Raises:
        BackupError: The machine id can't be read.
    """
    home = home or default_paths().home
    text = f"signal-backup\0{_machine_id()}\0{home}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:_ID_LENGTH]


def _machine_id() -> str:
    try:
        value = _read_machine_id().strip()
    except OSError as error:
        raise BackupError(f"can't read this PC's machine id: {error}") from error
    if not value:
        raise BackupError("this PC's machine id is empty")
    return value


def _read_machine_id() -> str:
    if sys.platform != "win32":
        return _MACHINE_ID_FILE.read_text(encoding="ascii")
    import winreg

    access = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
    name = r"SOFTWARE\Microsoft\Cryptography"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, name, 0, access) as key:
        return str(winreg.QueryValueEx(key, "MachineGuid")[0])

"""Where the programs rooms starts are: never the current folder.

Top level, stdlib only. The daemon's current folder can be a synced room folder, whose files other
members write, and Windows looks for a bare program name there before PATH. So every program is
started by the path found here: an absolute PATH entry, or Windows' own System32.
"""

import os
import shutil
from pathlib import Path


def find_program(name: str) -> str | None:
    """Like `shutil.which`, but never the current folder, which Windows would search first."""
    if Path(name).is_absolute():
        return shutil.which(name)
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(entry.strip('"'))
        # A name with a folder part is looked up there alone (PATHEXT still applies).
        found = shutil.which(folder / name) if folder.is_absolute() else None
        if found:
            return str(found)
    return None


def program(name: str) -> str:
    """The absolute path to start `name` by.

    Raises:
        FileNotFoundError: it isn't on any absolute PATH entry.
    """
    found = find_program(name)
    if found is None:
        raise FileNotFoundError(name)
    return found


def system_program(name: str) -> str:
    """The absolute path of one of Windows' own programs (`name` includes `.exe`)."""
    return str(Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / name)

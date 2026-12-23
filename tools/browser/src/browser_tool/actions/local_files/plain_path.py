"""The first, lexical check of a local path: is it a plain absolute path of this platform?

Nothing here touches the filesystem, so a share or device path is refused before
anything opens it.
"""

import os
import re
import sys
from pathlib import Path

from browser_tool.actions.errors import ActionError

# "C:\..." or "C:/...": a drive letter, one separator, then not a second one.
DRIVE_PATH_RE = re.compile(r"[A-Za-z]:[\\/](?![\\/])")
# Windows device names, which open a device whatever the folder or extension.
DEVICE_NAME_RE = re.compile(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", re.IGNORECASE)

NOT_ABSOLUTE = (
    "refused: give the file's full path on a drive (e.g. C:\\src\\Signal\\life\\...); "
    "network shares and device paths are never opened"
)
NOT_ABSOLUTE_POSIX = "refused: give the file's full path (e.g. /home/you/Signal/life/...)"
DEVICE_NAME = "refused: that names a Windows device or a data stream, not a file"


def plain_path(path: str) -> Path:
    """`path` as a Path, checked without touching the filesystem.

    Args:
        path: The path the model gave.

    Raises:
        ActionError: On Windows, NOT_ABSOLUTE for anything but a plain drive-letter
            path and DEVICE_NAME for a device name or a ":" past the drive.
            Elsewhere, NOT_ABSOLUTE_POSIX unless it starts with one "/" and has no NUL.
    """
    if sys.platform != "win32":
        # ":" and backslashes are ordinary characters here.
        if not path.startswith("/") or path.startswith("//") or "\0" in path:
            raise ActionError(NOT_ABSOLUTE_POSIX)
        return Path(path)
    if not DRIVE_PATH_RE.match(path):
        raise ActionError(NOT_ABSOLUTE)
    given = Path(path)
    for part in given.parts[1:]:
        # Windows reads the name before the first dot, trailing spaces dropped:
        # "nul.txt" and "CON .log" are devices too.
        if ":" in part or DEVICE_NAME_RE.fullmatch(part.split(".")[0].rstrip(" ")):
            raise ActionError(DEVICE_NAME)
    # abspath is lexical (GetFullPathNameW); it must still give a drive path.
    if not DRIVE_PATH_RE.match(os.path.abspath(given)):
        raise ActionError(NOT_ABSOLUTE)
    return given

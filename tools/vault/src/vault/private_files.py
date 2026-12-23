"""Creating the vault's folder and files so only this user can read them (POSIX modes).

On Windows the profile folder's ACL already does that, and nothing changes.
"""

import os
import sys
from pathlib import Path

PRIVATE_FILE_MODE = 0o600
PRIVATE_DIR_MODE = 0o700


def private_opener(path: str | Path, flags: int) -> int:
    """An `open(..., opener=)` that leaves the file 0600, an existing loose one included.

    Raises:
        OSError: The file can't be opened or changed.
    """
    descriptor = os.open(path, flags, PRIVATE_FILE_MODE)
    if sys.platform != "win32":
        os.fchmod(descriptor, PRIVATE_FILE_MODE)
    return descriptor


def make_private_dir(path: Path) -> None:
    """Create `path` if missing and make it 0700.

    Raises:
        OSError: It can't be created or changed.
    """
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        path.chmod(PRIVATE_DIR_MODE)

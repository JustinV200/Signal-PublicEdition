"""The agents file's own file handling: replacing it, and copying it aside.

Kept apart from store.py so that stays about what goes into the file.
"""

import itertools
import os
import re
import time
from pathlib import Path

# The copy of a file that load() couldn't take in whole: agents.json.before-<epoch s>.
BEFORE_SUFFIX = ".before"
# How long replace_file waits before its second try when another process has the file open.
BUSY_RETRY_S = 0.05


def newest_copy(path: Path) -> Path | None:
    """The latest copy of path by the time and number in its name; None without one."""
    name = re.compile(re.escape(path.name + BEFORE_SUFFIX) + r"-(\d+)(?:-(\d+))?")
    copies = [
        (int(found[1]), int(found[2] or 1), copy)
        for copy in path.parent.iterdir()
        if (found := name.fullmatch(copy.name))
    ]
    return max(copies)[2] if copies else None


def write_copy(path: Path, content: bytes) -> Path:
    """Write content to a copy of path that doesn't exist yet, and return it.

    Raises:
        OSError: The copy couldn't be written; no half-written one is left.
    """
    stem = f"{path.name}{BEFORE_SUFFIX}-{int(time.time())}"
    for number in itertools.count(1):
        copy = path.with_name(stem if number == 1 else f"{stem}-{number}")
        try:
            # "x": never over an earlier copy made in the same second.
            file = copy.open("xb")
        except FileExistsError:
            continue
        try:
            with file:
                file.write(content)
        except OSError:
            copy.unlink(missing_ok=True)  # Ours: "x" made it just now.
            raise
        return copy


def replace_file(source: Path, target: Path) -> None:
    """os.replace, tried once more when Windows has the target open (sessions land, antivirus).

    Raises:
        OSError: The file couldn't be replaced.
    """
    try:
        os.replace(source, target)
    except PermissionError:
        time.sleep(BUSY_RETRY_S)
        os.replace(source, target)

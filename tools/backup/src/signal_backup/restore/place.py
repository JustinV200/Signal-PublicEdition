"""Add one file where nothing is. Nothing here replaces or deletes a file that exists."""

import os
import shutil
import stat
import tempfile
from pathlib import Path

_LONG = "\\\\?\\"


def long_path(path: Path) -> Path:
    """On Windows, the form that isn't cut off at 260 characters (restores nest deeply)."""
    if os.name != "nt" or str(path).startswith(_LONG):
        return path
    return Path(_LONG + os.path.abspath(path))


def is_inside(folder: Path, root: Path) -> bool:
    """Whether `folder`, with links and junctions followed, is `root` or below it."""
    real = Path(os.path.normcase(os.path.realpath(folder)))
    return real.is_relative_to(os.path.normcase(os.path.realpath(root)))


def add_file(source: Path, target: Path) -> bool:
    """Copy `source` to `target` unless something is there.

    It's written beside the target and then linked to its name, which fails if the name is
    taken, however late it was.

    Returns:
        False if something was there.

    Raises:
        OSError: It couldn't be copied, or the drive can't link files.
    """
    if os.path.lexists(target):
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(dir=target.parent, suffix=".restoring")
    temp = Path(temp_name)
    try:
        with os.fdopen(descriptor, "wb") as out, source.open("rb") as content:
            shutil.copyfileobj(content, out)
            out.flush()
            os.fsync(out.fileno())
        _copy_times(source, temp)
        try:
            os.link(temp, target)
        except FileExistsError:
            return False
    finally:
        temp.unlink(missing_ok=True)
    return True


def _copy_times(source: Path, temp: Path) -> None:
    status = source.stat()
    os.utime(temp, ns=(status.st_atime_ns, status.st_mtime_ns))
    # Windows keeps "read only" in the mode, which would stop the temp name being removed.
    if os.name != "nt":
        temp.chmod(stat.S_IMODE(status.st_mode))

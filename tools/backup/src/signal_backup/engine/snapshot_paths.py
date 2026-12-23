"""How a path on disk is written inside a snapshot: C:\\a is /C/a, a POSIX path is itself."""

from pathlib import Path


def snapshot_path(path: Path) -> str:
    """The path as `restic ls`, `dump` and `restore` name it."""
    if not path.drive:
        return path.as_posix()
    return "/" + path.as_posix().replace(":", "", 1)

"""The one place that compares what was asked for with what restic saved.

Everything in the request's roots must be in the snapshot, whatever kept it out: an exclude
pattern, a read error restic didn't mention, or a bug. What's left out on purpose never gets
into the roots (staging decides that).
"""

import os
from collections.abc import Iterable
from pathlib import Path

from signal_backup.engine.snapshot_paths import snapshot_path
from signal_backup.parts import Excludes

# What a name that isn't UTF-8 decodes to; such a path can't be backed up by that name.
_UNDECODED = "\ufffd"


def _has_a_file(folder: Path, excludes: Excludes) -> bool:
    """Whether the folder holds a regular file that no pattern below it drops."""
    try:
        with os.scandir(folder) as entries:
            found = list(entries)
    except OSError:
        return False  # restic and the walk name a folder that can't be read
    for entry in found:
        path = Path(entry.path)
        if excludes.matches(path):
            continue
        if entry.is_file(follow_symlinks=False):
            return True
        is_folder = entry.is_dir(follow_symlinks=False) and not entry.is_junction()
        if is_folder and _has_a_file(path, excludes):
            return True
    return False


def left_out(asked: list[Path], excludes: Excludes, listed: Iterable[tuple[str, str]]) -> list[str]:
    """The asked-for paths the snapshot lacks.

    Args:
        asked: Every file and folder that should be saved.
        excludes: The snapshot's patterns: a folder holding only what they drop is complete.
        listed: (type, path) of everything in the snapshot.
    """
    files: dict[str, Path] = {}
    folders: dict[str, Path] = {}
    for root in asked:
        if os.path.isdir(root) and not os.path.islink(root):
            folders[os.path.normcase(snapshot_path(root))] = root
        else:
            files[os.path.normcase(snapshot_path(root))] = root
    for kind, path in listed:
        if kind == "dir":
            continue
        key = os.path.normcase(path)
        files.pop(key, None)
        while folders and (parent := os.path.dirname(key)) != key:
            folders.pop(parent, None)
            key = parent
    # A file that has gone since isn't missed.
    missed = [
        str(root) for root in files.values() if os.path.lexists(root) or _UNDECODED in str(root)
    ]
    return missed + [str(root) for root in folders.values() if _has_a_file(root, excludes)]

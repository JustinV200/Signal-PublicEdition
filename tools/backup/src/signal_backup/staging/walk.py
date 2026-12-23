"""Walk one folder as restic should see it: leave marked folders out, find the databases to
copy and count the size of each folder.
"""

import os
import stat
from dataclasses import dataclass, field
from pathlib import Path

from signal_backup.parts import REASONS, Excludes
from signal_backup.staging.measure import count, size_below

# Sizes are kept per folder this many levels below the walked folder.
SIZE_DEPTH = 2
_DATABASE_SUFFIXES = (".db", ".sqlite", ".sqlite3")


@dataclass
class WalkResult:
    """What one walk found.

    Attributes:
        databases: Files that may be live SQLite databases.
        sizes: Bytes per folder.
        problems: Folders that couldn't be looked into.
        left_out: [bytes, files] of what was passed over, by reason.
    """

    databases: list[Path] = field(default_factory=list)
    sizes: dict[str, int] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    left_out: dict[str, list[int]] = field(default_factory=dict)


def walk(root: Path, excludes: Excludes) -> WalkResult:
    """Every file below `root` that isn't left out. Links aren't followed.

    What a virtualenv or tagged cache met on the way leaves out is added to `excludes`, so
    restic skips what we did. `root` itself is never one: it was asked for.
    """
    result = WalkResult()
    excludes.keep_root(root)
    if os.path.isfile(root):
        _see_file(root, root, result, set())
        return result
    pending = [root]
    while pending:
        folder = pending.pop()
        left = excludes.left_in(folder)
        for path in left:
            excludes.add_path(path)
        if folder in left:
            count(result.left_out, "rebuilt", *size_below(folder))
            continue
        try:
            with os.scandir(folder) as entries:
                found = list(entries)
        except FileNotFoundError:
            continue  # it went while we looked
        except OSError as error:
            result.problems.append(f"couldn't look into {folder}: {error.strerror}")
            continue
        names = {entry.name for entry in found}
        for entry in found:
            path = Path(entry.path)
            if reason := excludes.why(path):
                # The owner's entries are measured one by one, by `build`.
                if reason in REASONS:
                    count(result.left_out, reason, *size_below(path))
                continue
            if entry.is_dir(follow_symlinks=False) and not entry.is_junction():
                pending.append(path)
            elif entry.is_file(follow_symlinks=False):
                _see_file(root, path, result, names)
    return result


def _see_file(root: Path, path: Path, result: WalkResult, siblings: set[str]) -> None:
    try:
        status = path.stat()
    except OSError:
        return  # gone, or restic will report it
    if not stat.S_ISREG(status.st_mode):
        return
    above = path.relative_to(root).parts[:-1][:SIZE_DEPTH]
    key = str(root.joinpath(*above))
    result.sizes[key] = result.sizes.get(key, 0) + status.st_size
    if path.suffix.lower() in _DATABASE_SUFFIXES or f"{path.name}-wal" in siblings:
        result.databases.append(path)

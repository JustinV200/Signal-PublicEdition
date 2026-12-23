"""Walking one folder for the files that go: what's left out, and what has to be named."""

import fnmatch
import os
import stat
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from signal_fleet.payload.longpath import native

# Folders that are rebuilt, never written by hand.
REBUILT = frozenset(
    {
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        ".hypothesis",
        ".gradle",
        ".venv",
    }
)
MARKERS = ("pyvenv.cfg", "CACHEDIR.TAG")


def path_key(path: Path | str) -> str:
    """A path as this file system compares it."""
    return os.path.normcase(os.path.normpath(str(path)))


@dataclass
class Rules:
    """What a walk passes by.

    `patterns` are absolute paths in which `*` stands for part of one name; `pruned` are paths
    (as `path_key` gives them) that another part or git takes care of.
    """

    patterns: tuple[str, ...] = ()
    pruned: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        self._split = [Path(path_key(pattern)).parts for pattern in self.patterns]

    def leaves_out(self, path: str) -> bool:
        """Whether `path` itself is left out; a walk never goes into such a folder."""
        key = path_key(path)
        if key in self.pruned:
            return True
        parts = Path(key).parts
        return any(
            len(rule) == len(parts) and all(map(fnmatch.fnmatchcase, parts, rule))
            for rule in self._split
        )


@dataclass(frozen=True)
class Found:
    """One thing a walk met. `kind` is "file", "link" or "unreadable"."""

    kind: str
    path: str
    rel: str  # with "/"
    status: os.stat_result | None = None


def is_rebuilt(folder: str) -> bool:
    """Whether the folder is a cache, a virtualenv or the like."""
    return os.path.basename(folder) in REBUILT or any(
        os.path.isfile(native(os.path.join(folder, marker))) for marker in MARKERS
    )


def walk(root: Path, rules: Rules) -> Iterator[Found]:
    """Every file below `root`, links and unreadable entries told apart, in name order."""
    yield from _folder(str(root), "", rules.leaves_out)


def _folder(folder: str, prefix: str, leaves_out: Callable[[str], bool]) -> Iterator[Found]:
    try:
        with os.scandir(native(folder)) as scan:
            entries = sorted(scan, key=lambda entry: entry.name)
    except OSError:
        yield Found("unreadable", folder, prefix.rstrip("/"))
        return
    for entry in entries:
        path = os.path.join(folder, entry.name)
        rel = prefix + entry.name
        if leaves_out(path):
            continue
        try:
            if entry.is_symlink() or entry.is_junction():
                yield Found("link", path, rel)
            elif entry.is_dir(follow_symlinks=False):
                if not is_rebuilt(path):
                    yield from _folder(path, rel + "/", leaves_out)
            elif not entry.name.endswith("-shm"):
                status = os.stat(native(path))
                # A socket or a pipe is a running program's, not data.
                if stat.S_ISREG(status.st_mode):
                    yield Found("file", path, rel, status)
        except OSError:
            yield Found("unreadable", path, rel)


def size_of(path: Path | str) -> int:
    """The bytes of a file or of everything in a folder; links aren't followed."""
    try:
        status = os.lstat(native(path))
        if not stat.S_ISDIR(status.st_mode) or os.path.isjunction(path):
            return status.st_size
        with os.scandir(native(path)) as scan:
            names = [entry.name for entry in scan]
    except OSError:
        return 0
    return sum(size_of(os.path.join(str(path), name)) for name in names)

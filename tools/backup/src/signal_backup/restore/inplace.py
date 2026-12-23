"""The second half of `--in-place`: add to the live folders what they lack, out of an
extracted copy. Paths come from this PC's parts, so a backup from another system lands right.
"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from signal_backup.parts import Part
from signal_backup.restore import rooms
from signal_backup.restore.place import add_file, is_inside, long_path

_SIDE_SUFFIXES = ("-wal", "-shm", "-journal")
_DATABASE_SUFFIXES = (".db", ".sqlite", ".sqlite3")
_HEADER = b"SQLite format 3\x00"
# What a running tool writes about itself, under any tools/<tool>/.state or .cache.
_TOOL_STATE = re.compile(r"(^|/)tools/[^/]+/\.(state|cache)/")
_RUNTIME_NAMES = ("daemon.json", "sidecar.json", "token")
_RUNTIME_ENDS = ("-token", ".pid", ".lock")


@dataclass(frozen=True)
class Item:
    """One extracted file and where it goes."""

    part_id: str
    rel: str
    source: Path
    target: Path
    root: Path


@dataclass
class Counts:
    """What happened to the files."""

    added: int = 0
    there: int = 0
    left_out: int = 0
    failed: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def is_runtime(path: str) -> bool:
    """Whether a file (as "/"-separated path) belongs to a run of a tool, not to its state."""
    found = _TOOL_STATE.search(path)
    if not found:
        return False
    below = path[found.end() :].split("/")
    name = below[-1]
    return "run-requests" in below[:-1] or name in _RUNTIME_NAMES or name.endswith(_RUNTIME_ENDS)


def put_back(out: Path, parts: dict[str, Part], folders: dict[str, str], databases: set) -> Counts:
    """Add every extracted file that isn't there yet. Rooms data is never added.

    Args:
        out: The extracted copy.
        parts: This PC's parts by id.
        folders: {part id: its folder's name in `out`}, tree and file parts only.
        databases: (part id, path within the part) of each staged database.
    """
    counts = Counts()
    items = _collect(out, parts, folders, counts)
    items = [item for item in items if not rooms.is_unit(item.part_id, item.rel)]
    for item in _wanted(items, databases, counts):
        _add(item, counts)
    return counts


def _collect(
    out: Path, parts: dict[str, Part], folders: dict[str, str], counts: Counts
) -> list[Item]:
    items = []
    for part_id, folder in folders.items():
        source_root = long_path(out / folder)
        if not source_root.is_dir():
            continue
        if part_id not in parts:
            counts.notes.append(f"{part_id}: this PC has no such part, so it was not put back")
            continue
        part = parts[part_id]
        root = long_path(part.path.parent if part.kind == "file" else part.path)
        for where, names, files in os.walk(source_root):
            below = Path(where).relative_to(source_root)
            links = [n for n in names if _is_link(Path(where, n))]
            counts.left_out += len(links)
            for name in files:
                source = Path(where, name)
                if _is_link(source):
                    counts.left_out += 1
                    continue
                rel = (below / name).as_posix()
                target = long_path(part.path) if part.kind == "file" else root / below / name
                items.append(Item(part_id, rel, source, target, root))
    return items


def _is_link(path: Path) -> bool:
    return path.is_symlink() or os.path.isjunction(path)


def _wanted(items: list[Item], databases: set, counts: Counts) -> list[Item]:
    """Those to add: not a runtime file, not there, and no part of a database that is there.

    All of it is decided before anything is added, so a database's own files don't block
    each other.
    """
    todo = []
    for item in items:
        if is_runtime(item.target.as_posix()):
            counts.left_out += 1
        elif os.path.lexists(item.target) or _has_its_database(item, databases):
            counts.there += 1
        else:
            todo.append(item)
    return todo


def _has_its_database(item: Item, databases: set) -> bool:
    name = item.target.name
    side = next((s for s in _SIDE_SUFFIXES if name.endswith(s)), "")
    base = item.target.with_name(name.removesuffix(side))
    is_database = (
        bool(side)
        or (item.part_id, item.rel) in databases
        or name.lower().endswith(_DATABASE_SUFFIXES)
        or _starts_as_database(item.source)
    )
    return is_database and any(
        os.path.lexists(base.with_name(base.name + s)) for s in ("", *_SIDE_SUFFIXES)
    )


def _starts_as_database(source: Path) -> bool:
    try:
        with source.open("rb") as file:
            return file.read(len(_HEADER)) == _HEADER
    except OSError:
        return False  # adding it will meet the same error and say so


def _add(item: Item, counts: Counts) -> None:
    if not is_inside(item.target.parent, item.root):
        counts.left_out += 1  # a link or junction leads out of the part
        return
    try:
        if add_file(item.source, item.target):
            counts.added += 1
        else:
            counts.there += 1
    except OSError as error:
        counts.failed.append(f"{item.part_id}/{item.rel}: {error.strerror or error}")

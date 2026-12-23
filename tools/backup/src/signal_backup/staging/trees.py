"""The tree and file parts: where each really is, and the databases copied out of them."""

import os
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from signal_backup.errors import BackupError
from signal_backup.parts import Excludes, Part
from signal_backup.staging.measure import count
from signal_backup.staging.sqlite import copy_database, live_files, wants_copy
from signal_backup.staging.walk import walk


def real_path(path: Path) -> Path:
    """Where a path leads; itself if no link is involved. restic would save a link as a link."""
    real = os.path.realpath(path)
    return path if os.path.normcase(real) == os.path.normcase(path) else Path(real)


@dataclass
class Walked:
    """What walking the tree parts gave.

    Attributes:
        databases: (part id, path within the part) of each copy made.
        copied: The live files those copies stand in for.
        sizes: Bytes per folder.
        problems: What couldn't be read or copied.
        left_out: [bytes, files] left out of the trees, by reason.
    """

    databases: list[tuple[str, Path]] = field(default_factory=list)
    copied: set[Path] = field(default_factory=set)
    sizes: dict[str, int] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    left_out: dict[str, list[int]] = field(default_factory=dict)


def resolve_trees(parts: list[Part]) -> list[Part]:
    """The tree and file parts that are there, each at the place it really is."""
    return [
        replace(part, path=real_path(part.path))
        for part in parts
        if part.kind != "git" and part.exists
    ]


def copy_databases(trees: list[Part], excludes: Excludes, into: Path) -> Walked:
    """Walk each tree part, copy its databases into `into` and leave the live files out once
    copied.
    """
    result = Walked()
    for part in trees:
        if excludes.rejects(part.path):
            continue  # left_out names it, unless it was excluded on purpose
        found = walk(part.path, excludes)
        result.sizes.update(found.sizes)
        result.problems += found.problems
        for reason, numbers in found.left_out.items():
            count(result.left_out, reason, *numbers)
        folder = into / re.sub(":", "-", part.id)
        for path in found.databases:
            rel = Path(path.name) if path == part.path else path.relative_to(part.path)
            if not wants_copy(rel, path, part.id):
                continue
            try:
                copy_database(path, folder / rel)
            except BackupError as error:
                result.problems.append(str(error))
                continue
            for live in live_files(path):
                excludes.add_path(live)
                result.copied.add(live)
            result.databases.append((part.id, rel))
    return result

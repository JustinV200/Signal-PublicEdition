"""Where each part lands on the new PC, and whether its folders can be made and filled."""

import hashlib
import os
import re
import shutil
import tempfile
from collections.abc import Iterable
from pathlib import Path

from signal_fleet.move import Roots
from signal_fleet.payload import WORKTREE, native
from signal_fleet.place.translate import Pairs, map_path

# Kept free on every drive the move writes to, on top of what arrives.
SPARE_BYTES = 5 * 1024**3


def safe_name(part: str) -> str:
    """A part id as one folder name (under replaced/ and from-old-pc/)."""
    if part.startswith(WORKTREE):
        last = re.split(r"[\\/]", part.rstrip("\\/"))[-1]
        digest = hashlib.sha256(part.encode("utf-8", "surrogatepass")).hexdigest()[:8]
        part = f"worktree-{last}-{digest}"
    name = re.sub(r"[^A-Za-z0-9._-]", "-", part)
    return name if name.strip(".") else "part"


def part_folder(part: str, old: Roots, new: Roots, pairs: Pairs) -> str | None:
    """The folder of `part` on the new PC, or None when this PC has no place for it.

    This PC's own folder of that id wins, except for "extra:<n>": the number is only a place in
    a list, so an extra path goes where its old path maps to.
    """
    if part == "signal":
        return new.repo_root
    if part.startswith(WORKTREE):
        return map_path(part.removeprefix(WORKTREE), pairs, new.platform)
    if not part.startswith("extra:") and part in new.parts:
        return new.parts[part]
    return map_path(old.parts[part], pairs, new.platform)


def blocked_by(target: Path, root: Path) -> str | None:
    """What keeps a file from being written at `target` without leaving `root`, or None."""
    step = root
    pieces = target.relative_to(root).parts
    for number, piece in enumerate(pieces, 1):
        step = step / piece
        path = native(step)
        if os.path.islink(path) or os.path.isjunction(path):
            return "its place goes through a link"
        if number == len(pieces) and os.path.isdir(path):
            return "a folder is in its place"
        if number < len(pieces) and os.path.exists(path) and not os.path.isdir(path):
            return "a file is where a folder should be"
    return None


def make_folder(folder: Path, mode: int) -> None:
    """Make `folder` and what's missing above it with `mode`; folders already there stay."""
    missing = []
    step = folder
    while not os.path.isdir(native(step)) and step != step.parent:
        missing.append(step)
        step = step.parent
    for path in reversed(missing):
        try:
            os.mkdir(native(path))
        except FileExistsError:
            continue
        if os.name != "nt":
            os.chmod(path, mode)


def cannot_write(folders: dict[Path, int]) -> list[str]:
    """Make each folder and write to it once; the problems in words."""
    problems = []
    for folder, mode in sorted(folders.items()):
        try:
            make_folder(folder, mode)
            with tempfile.NamedTemporaryFile(dir=native(folder), prefix=".fleet-") as probe:
                probe.write(b"x")
        except OSError as error:
            problems.append(f"this PC can't write in {folder}: {error.strerror}")
    return problems


def _nearest(folder: Path) -> Path:
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    return folder


def too_full(needs: Iterable[tuple[Path, int]]) -> list[str]:
    """For each drive: what goes there plus SPARE_BYTES must be free."""
    drives: dict[int, tuple[Path, int]] = {}
    for folder, size in needs:
        there = _nearest(folder)
        drive = there.stat().st_dev
        drives[drive] = (there, drives.get(drive, (there, 0))[1] + size)
    problems = []
    for folder, size in drives.values():
        needed = size + SPARE_BYTES
        if shutil.disk_usage(folder).free < needed:
            problems.append(
                f"not enough room on the drive of {folder}: {needed / 1024**3:.1f} GB must be free"
            )
    return problems

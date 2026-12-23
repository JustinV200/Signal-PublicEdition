"""Sizes of what a snapshot leaves out, for `status`. Nothing here decides what is left out."""

import fnmatch
import os
import stat
from pathlib import Path

from signal_backup.errors import BackupError
from signal_backup.parts import NAMES
from signal_backup.staging.git import try_git

_NAMES = tuple(os.path.normcase(name) for name in NAMES)


def size_below(path: Path, skip: frozenset[str] = frozenset()) -> tuple[int, int]:
    """(bytes, files) of a file, or of everything below a folder. Links aren't followed; what
    can't be looked at counts as nothing.

    Args:
        skip: Folders not to go into, normcased.
    """
    total = files = 0
    pending = [path]
    while pending:
        current = pending.pop()
        try:
            status = os.lstat(current)
            if stat.S_ISREG(status.st_mode):
                total, files = total + status.st_size, files + 1
            elif stat.S_ISDIR(status.st_mode) and not os.path.isjunction(current):
                with os.scandir(current) as entries:
                    found = [Path(entry.path) for entry in entries]
                pending += [f for f in found if os.path.normcase(f) not in skip]
        except OSError:
            continue
    return total, files


def count(left_out: dict, key: str, size: int, files: int) -> None:
    """Add to one key's [bytes, files]."""
    before = left_out.get(key, [0, 0])
    left_out[key] = [before[0] + size, before[1] + files]


def ignored_size(checkout: Path, skip: frozenset[str]) -> tuple[int, int] | None:
    """(bytes, files) git ignores in a checkout, without what's rebuilt anyway. None if git
    can't say.

    Args:
        skip: Folders not to count, normcased: other checkouts and a saved `.scratch`.
    """
    args = ("ls-files", "-o", "-i", "--exclude-standard", "--directory", "-z")
    try:
        done = try_git(checkout, *args)
    except BackupError:
        return None
    if done.code != 0:
        return None
    total = files = 0
    for name in filter(None, done.out.split("\0")):
        steps = Path(name.rstrip("/")).parts
        comps = [os.path.normcase(step) for step in steps]
        if any(fnmatch.fnmatchcase(comp, rebuilt) for comp in comps for rebuilt in _NAMES):
            continue
        path = checkout.joinpath(*steps)
        inside = (checkout.joinpath(*steps[:end]) for end in range(1, len(steps) + 1))
        if not any(os.path.normcase(step) in skip for step in inside):
            size, found = size_below(path, skip)
            total, files = total + size, files + found
    return total, files

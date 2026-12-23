"""Download a part of the target each run and check it against the file names.

A listing shows a lost or cut file, not a changed one. Every key file is read each run, every
index and snapshot file again within a week of runs, and the data a budget's worth at a time.
"""

import math
from datetime import datetime
from pathlib import Path

from signal_backup import engine
from signal_backup.engine import RepoFile
from signal_backup.target.base import Target
from signal_backup.target.verify import check_files

_READ_KINDS = ("keys", "snapshots", "index", "data")
_CYCLE_RUNS = 7


def _local_files(repo: Path) -> list[RepoFile]:
    return [file for file in engine.scan_repo(repo).values() if file.kind in _READ_KINDS]


def _pick(files: list[RepoFile], seen: dict[str, str], budget: int) -> list[RepoFile]:
    """What this run reads.

    All key files; the unread index and snapshot files and the longest-unread seventh of the
    others; then data, never read first, until the budget, and at least one.
    """

    def age(file: RepoFile) -> tuple[bool, float, str]:
        read_at = seen.get(file.name)
        when = datetime.fromisoformat(read_at).timestamp() if read_at else 0.0
        return read_at is not None, when, file.name

    small = sorted((f for f in files if f.kind in ("snapshots", "index")), key=age)
    unread = [f for f in small if f.name not in seen]
    due = [f for f in small if f.name in seen][: math.ceil(len(small) / _CYCLE_RUNS)]
    picked = [f for f in files if f.kind == "keys"] + unread + due
    spent = sum(file.size for file in picked)
    for count, file in enumerate(sorted((f for f in files if f.kind == "data"), key=age)):
        if count and spent + file.size > budget:
            break
        picked.append(file)
        spent += file.size
    return picked


def read_back(
    repo: Path,
    target: Target,
    seen: dict[str, str],
    budget: int,
    tmp: Path,
    now: datetime,
) -> dict[str, str]:
    """Check some of the target's files.

    Args:
        repo: The local repo, just mirrored.
        target: The copy to read.
        seen: {file name: when it was last read back, ISO}, without what the mirror just sent.
        budget: Bytes to download. Keys, indexes and snapshots that are due, and one data
            file, are read even past it.
        tmp: A folder for the downloads, emptied afterwards.
        now: The time recorded for what's read.

    Returns:
        The new `seen`, without files the repo no longer has.

    Raises:
        LocalDamage, TargetError: See `check_files`.
    """
    files = _local_files(repo)
    names = {file.name for file in files}
    picked = _pick(files, seen, budget)
    check_files(target, picked, tmp / "readback")
    kept = {name: when for name, when in seen.items() if name in names}
    return kept | {file.name: now.isoformat() for file in picked}


def read_back_bytes(repo: Path, seen: dict[str, str]) -> tuple[int, int]:
    """How many of the repo's bytes have been read back at least once: (read back, total)."""
    files = _local_files(repo)
    return sum(f.size for f in files if f.name in seen), sum(f.size for f in files)

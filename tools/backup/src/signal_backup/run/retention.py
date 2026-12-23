"""Which old snapshots go, remembering that it was us who dropped them, and the storage cap.

The cap only warns: old snapshots share nearly all their data with the newest, so dropping one
early frees little and may delete the only copy of a file.

forgotten.json: {"ids": [full snapshot id]}. The target's copy of a snapshot is only ever
deleted if it's named there.
"""

from pathlib import Path

from signal_backup.engine import Restic, scan_repo
from signal_backup.paths import BackupPaths
from signal_backup.run.status import read_state, write_durably

_TAGS = ("nightly", "partial")
_GIGABYTE = 1_000_000_000
_CLOSE_PERCENT = 80


def stored_bytes(repo: Path) -> int:
    """What the local repo takes, which is what the target holds.

    Raises:
        OSError: The repo couldn't be read.
    """
    return sum(file.size for file in scan_repo(repo).values())


def cap_warnings(stored: int, cap_gb: int) -> list[str]:
    """No numbers in the words: the brief turns numbers into N."""
    cap = cap_gb * _GIGABYTE
    if stored > cap:
        return [
            "the stored backups are over the storage cap and nothing old is left to delete. "
            "Backups go on; leave a folder out or raise cap_gb"
        ]
    if stored * 100 >= cap * _CLOSE_PERCENT:
        return ["the stored backups are close to the storage cap (see `backup status`)"]
    return []


def read_forgotten(paths: BackupPaths) -> set[str]:
    """The ids retention has named and the target may still hold."""
    return set(read_state(paths.forgotten_file).get("ids", []))


def keep_forgotten(paths: BackupPaths, ids: set[str]) -> None:
    """Save the list, on disk before this returns."""
    write_durably(paths.forgotten_file, {"ids": sorted(ids)})


def apply_retention(paths: BackupPaths, restic: Restic) -> None:
    """Drop old snapshots, never the highest number of either tag (a wrong clock could).

    The ids are saved before restic removes them, so a crash in between can't leave the target
    with snapshots nobody remembers.

    Raises:
        BackupError: restic failed, or the list couldn't be saved.
    """
    snapshots = restic.snapshots()  # lowest number first
    drop: set[str] = set()
    for tag in _TAGS:
        tagged = [snapshot.id for snapshot in snapshots if tag in snapshot.tags]
        if tagged:
            drop |= set(restic.removable(tag)) - {tagged[-1]}
    if not drop:
        return
    keep_forgotten(paths, read_forgotten(paths) | drop)
    restic.forget(sorted(drop))

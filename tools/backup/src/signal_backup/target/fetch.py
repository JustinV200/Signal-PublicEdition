"""Bring the target's copy of the repo down, in restic's own layout."""

import os
import shutil
from itertools import batched
from pathlib import Path

from signal_backup import engine
from signal_backup.engine import KINDS, RepoFile
from signal_backup.errors import TargetError
from signal_backup.target.base import Target

_FILES_PER_DOWNLOAD = 50


def _have(into: Path, kind: str, name: str) -> bool:
    """Whether an earlier, cut-short fetch already got this file whole.

    `config` isn't named by its contents and is small, so it's always fetched again.
    """
    path = engine.repo_path(into, kind, name)
    if kind == "config" or not path.is_file():
        return False
    return engine.is_intact(RepoFile(kind, name, path.stat().st_size, path))


def _fetch_group(target: Target, into: Path, kind: str, names: list[str]) -> None:
    """Download to a side folder and move into place only what matches its name."""
    part = into / "fetching"
    target.download(kind, names, part)
    for name in names:
        source = part / name
        if not engine.is_intact(RepoFile(kind, name, source.stat().st_size, source)):
            raise TargetError(
                f"a file in {kind} on the target is damaged (it doesn't match its name). Most "
                "files can still be restored by hand: see HOW-TO-RESTORE.txt in this PC's "
                "folder on the target"
            )
        path = engine.repo_path(into, kind, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        os.replace(source, path)


def fetch_repo(target: Target, into: Path) -> None:
    """Download every repo file to `into`, snapshots last. Run it again to resume.

    Args:
        target: The copy to fetch.
        into: The folder that becomes a restic repo. Repo files in it that the target no
            longer lists are removed, or restic's check would trip over them.

    Raises:
        TargetError: The target holds no backup, or a file couldn't be fetched whole.
    """
    for folder in (*KINDS[1:], "locks"):
        (into / folder).mkdir(parents=True, exist_ok=True)
    # Listed in reverse, so what a listed snapshot needs is in the listings made after it.
    listings = {kind: target.list(kind) for kind in reversed(KINDS)}
    if not listings["config"]:
        raise TargetError("the target holds no backup")
    for (kind, name), file in engine.scan_repo(into).items():
        if name not in listings[kind]:
            file.path.unlink()
    try:
        for kind in KINDS:
            wanted = sorted(name for name in listings[kind] if not _have(into, kind, name))
            for group in batched(wanted, _FILES_PER_DOWNLOAD):
                _fetch_group(target, into, kind, list(group))
    finally:
        shutil.rmtree(into / "fetching", ignore_errors=True)

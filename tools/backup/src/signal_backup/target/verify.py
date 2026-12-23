"""Read the target's files and judge them, without acting on a single bad download.

A download can arrive short or changed and still look like it worked. A file on the target only
counts as wrong once two more reads of it are whole, the same, and still wrong.
"""

import hashlib
import shutil
from collections.abc import Callable
from itertools import groupby
from pathlib import Path

from signal_backup import engine
from signal_backup.engine import RepoFile
from signal_backup.errors import LocalDamage, TargetError
from signal_backup.target.base import Target

_READS = 2


def _confirmed_wrong(
    target: Target, kind: str, name: str, folder: Path, is_right: Callable[[bytes], bool]
) -> bool:
    """Download again. False as soon as one read is right; True when the target's copy is wrong.

    Raises:
        TargetError: The reads were short or disagreed, so nothing can be said.
    """
    reads = []
    for _ in range(_READS):
        target.download(kind, [name], folder)
        data = (folder / name).read_bytes()
        (folder / name).unlink()
        if is_right(data):
            return False
        reads.append(data)
    listed = target.list(kind).get(name)
    if listed is None or len(set(reads)) != 1 or len(reads[0]) != listed.size:
        raise TargetError(f"a file in {kind} on the target can't be read reliably")
    return True


def config_differs(target: Target, ours: RepoFile, folder: Path) -> bool:
    """Whether the `config` on the target, which its listing shows, is not ours byte for byte.

    Raises:
        TargetError: It couldn't be read reliably.
    """
    mine = ours.path.read_bytes()
    target.download("config", ["config"], folder)
    same = (folder / "config").read_bytes() == mine
    (folder / "config").unlink()
    differs = not same and _confirmed_wrong(target, "config", "config", folder, mine.__eq__)
    shutil.rmtree(folder, ignore_errors=True)
    return differs


def _settle(target: Target, file: RepoFile, folder: Path) -> None:
    """A download didn't match its name: remove the target's copy only if ours can replace it.

    Raises:
        LocalDamage: Both copies are wrong. Nothing is removed.
        TargetError: The target's copy was wrong and is removed, or couldn't be read reliably.
    """

    def is_right(data: bytes) -> bool:
        return hashlib.sha256(data).hexdigest() == file.name

    if not _confirmed_wrong(target, file.kind, file.name, folder, is_right):
        return
    if not engine.is_intact(file):
        raise LocalDamage(
            f"a file in {file.kind} is damaged here and on the target; nothing was removed"
        )
    target.remove(file.kind, [file.name])
    raise TargetError(
        f"a file in {file.kind} on the target was damaged; it was removed and the next "
        "run sends it again"
    )


def check_files(target: Target, files: list[RepoFile], folder: Path) -> None:
    """Download the target's copies of `files` and check each against its name.

    Args:
        target: The copy to read.
        files: Local repo files, not `config`.
        folder: For the downloads; removed afterwards.

    Raises:
        LocalDamage, TargetError: See `_settle`; TargetError also if a download fails.
    """
    try:
        for kind, group in groupby(sorted(files, key=lambda f: f.kind), key=lambda f: f.kind):
            wanted = list(group)
            target.download(kind, [file.name for file in wanted], folder)
            for file in wanted:
                right = engine.file_sha256(folder / file.name) == file.name
                (folder / file.name).unlink()
                if not right:
                    _settle(target, file, folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)

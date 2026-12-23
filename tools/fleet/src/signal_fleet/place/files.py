"""Putting the planned files in place. Nothing of this PC's is written over: it moves to
replaced/<migration>/ first. Every step can be run again after a crash.
"""

import errno
import hashlib
import os
import shutil
import time
from collections.abc import Callable
from pathlib import Path

from signal_fleet.errors import FleetError
from signal_fleet.paths import FleetPaths, move_file
from signal_fleet.payload import WORKTREE, Staging, create_private, native, private_folder
from signal_fleet.place.prepared import Prepared, Step
from signal_fleet.place.targets import blocked_by, make_folder, safe_name

HELD_WAIT_S = 30
_PAUSE_S = 0.5
_ERROR_NOT_SAME_DEVICE = 17
_SQLITE = b"SQLite format 3\0"
_SIDECARS = ("-wal", "-shm", "-journal")


def file_hash(path: Path) -> str | None:
    """The SHA-256 of the file, or None when there's no file."""
    try:
        with open(native(path), "rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest()
    except (FileNotFoundError, IsADirectoryError):
        return None


def relocate(source: Path, target: Path) -> None:
    """Move `source` to `target`, durably, also across drives."""
    try:
        move_file(Path(native(source)), Path(native(target)))
        return
    except OSError as error:
        other = getattr(error, "winerror", None) == _ERROR_NOT_SAME_DEVICE
        if not other and error.errno != errno.EXDEV:
            raise
    part = target.with_name(target.name + ".fleet-part")
    with open(native(source), "rb") as reading, os.fdopen(create_private(part), "wb") as writing:
        shutil.copyfileobj(reading, writing, 1 << 20)
        writing.flush()
        os.fsync(writing.fileno())
    shutil.copystat(native(source), native(part))
    move_file(Path(native(part)), Path(native(target)))
    os.unlink(native(source))


def _while_held(path: Path, work: Callable[[], None]) -> None:
    """Run `work`, waiting a little while another program holds the file open."""
    end = time.monotonic() + HELD_WAIT_S
    while True:
        try:
            work()
            return
        except PermissionError:
            if time.monotonic() >= end:
                raise FleetError(
                    f"{path} is held open by another program; close it and run this again"
                ) from None
            time.sleep(_PAUSE_S)


def keep_aside(path: Path, kept: Path) -> None:
    """Move `path` to `kept` (or `kept.2` and on), so that nothing there is lost."""
    free, number = kept, 1
    while os.path.lexists(native(free)):
        number += 1
        free = kept.with_name(f"{kept.name}.{number}")
    make_folder(free.parent, 0o700)
    _while_held(path, lambda: relocate(path, free))


def _is_database(path: Path) -> bool:
    try:
        with open(native(path), "rb") as file:
            return file.read(len(_SQLITE)) == _SQLITE
    except OSError:
        return False


class _Placing:
    def __init__(self, staging: Staging, prepared: Prepared, paths: FleetPaths) -> None:
        self.staging, self.paths = staging, paths
        self.replaced = paths.replaced(staging.migration)
        self.planned = {os.path.normcase(step.target): step.sha256 for step in prepared.steps}
        self.named: list[str] = []

    def _old_sidecars(self, step: Step, target: Path, blob: Path) -> None:
        """A database's own -wal or journal here would be replayed over the arriving one."""
        if not (_is_database(blob) or _is_database(target)):
            return
        for suffix in _SIDECARS:
            side = target.with_name(target.name + suffix)
            if not os.path.isfile(native(side)):
                continue
            if self.planned.get(os.path.normcase(side)) != file_hash(side):
                kept = self.replaced / safe_name(step.part) / (step.rel + suffix)
                keep_aside(side, kept)

    def _place(self, step: Step, target: Path, blob: Path) -> None:
        here = os.path.isfile(native(blob))
        if file_hash(target) == step.sha256:
            if os.name != "nt" and not step.mode & 0o077:
                os.chmod(target, step.mode)
            if here:
                os.unlink(native(blob))
            return
        if not here:
            self.named.append(f"{step.part}/{step.rel} is still on the old PC")
            return
        if step.keep_old and os.path.lexists(native(target)):
            keep_aside(target, self.replaced / safe_name(step.part) / step.rel)
        if os.name != "nt":
            os.chmod(blob, step.mode)
        os.utime(native(blob), ns=(step.mtime_ns, step.mtime_ns))
        make_folder(target.parent, 0o700 if not step.mode & 0o077 else 0o755)
        _while_held(target, lambda: relocate(blob, target))

    def step(self, step: Step) -> None:
        target = Path(step.target)
        blob = self.staging.root / step.blob
        if step.part.startswith(WORKTREE) and not target.is_relative_to(self.paths.from_old_pc):
            target = self._worktree_target(step, target)
        self._old_sidecars(step, target, blob)
        self._place(step, target, blob)
        # The received copy of a translated or merged file holds the same secrets.
        if step.blob.startswith("derived/"):
            received = self.staging.blob(step.key)
            received.unlink(missing_ok=True)

    def _worktree_target(self, step: Step, target: Path) -> Path:
        """The planned place, or from-old-pc when that worktree wasn't made."""
        root = target.parents[step.rel.count("/")]
        if (root / ".git").exists() and not blocked_by(target, root):
            return target
        aside = self.paths.from_old_pc / safe_name(step.part) / step.rel
        self.named.append(f"{root}: the worktree isn't there, so its {step.rel} is in {aside}")
        return aside


def place_files(
    staging: Staging, prepared: Prepared, paths: FleetPaths, *, worktrees: bool = False
) -> list[str]:
    """Follow the plan; returns lines naming what couldn't be placed.

    Args:
        worktrees: True for the files of linked worktrees (after git made them), else the rest.

    Raises:
        FleetError: a file stayed held open; running again goes on.
        OSError: the disk is full or a folder can't be written.
    """
    placing = _Placing(staging, prepared, paths)
    private_folder(paths.state)
    for step in prepared.steps:
        if step.part.startswith(WORKTREE) == worktrees:
            placing.step(step)
    return placing.named

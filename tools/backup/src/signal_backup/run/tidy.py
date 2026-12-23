"""After a mirror that passed: retention, a weekly prune, deleting from the target and from its
trash, and the storage cap.
"""

import logging
import shutil
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from signal_backup.errors import TargetError
from signal_backup.paths import BackupPaths
from signal_backup.run.deps import RunDeps
from signal_backup.run.retention import (
    apply_retention,
    cap_warnings,
    keep_forgotten,
    read_forgotten,
    stored_bytes,
)
from signal_backup.run.status import read_state, write_durably
from signal_backup.target import delete_extras, mirror_up

PRUNE_EVERY = timedelta(days=7)
# How mirror.delete_extras words that case.
_UNKNOWN = "snapshots this PC doesn't know"
_TRASH_WORDS = "files deleted from the backup are still in Proton's trash and use space"
_log = logging.getLogger(__name__)


def tidy(deps: RunDeps, now: datetime) -> list[str]:
    """Drop what's old, here and on the target. The backup is already good; nothing is raised.

    Returns:
        Warnings: it failed, the trash still holds our files, or the storage cap is near.
    """
    try:
        warnings = _tidy(deps, now)
    except Exception as error:  # whatever it is, tonight's backup stands
        _log.exception("tidying up failed")
        # Deletes stay blocked until the local repo has those snapshots again.
        advice = " (run `backup adopt`)" if _UNKNOWN in str(error) else ""
        warnings = [f"tidying up failed: {error}{advice}"]
    return [*warnings, *_cap(deps)]


def _cap(deps: RunDeps) -> list[str]:
    try:
        return cap_warnings(stored_bytes(deps.paths.repo), deps.settings.cap_gb)
    except OSError as error:
        _log.error("the local backup couldn't be measured: %s", error)
        return ["the size of the stored backups couldn't be measured"]


def forget_sent(paths: BackupPaths, sent: frozenset[str]) -> dict:
    """Take the files just sent out of the read-back record, on disk: the new copies haven't
    been read.

    Returns:
        The record without them.
    """
    seen = read_state(paths.readback_file)
    seen = {name: when for name, when in seen.items() if name not in sent}
    write_durably(paths.readback_file, seen)
    return seen


def _tidy(deps: RunDeps, now: datetime) -> list[str]:
    paths = deps.paths
    _remove_leftovers(paths)
    apply_retention(paths, deps.restic)
    if _is_prune_due(read_state(paths.run_state_file).get("last_prune_at"), now):
        deps.restic.prune()
        state = read_state(paths.run_state_file)
        write_durably(paths.run_state_file, {**state, "last_prune_at": now.isoformat()})
    # A file the repo lost looks like a pruned one, so nothing is deleted unless this passes.
    deps.restic.check()
    forgotten = read_forgotten(paths)
    with tempfile.TemporaryDirectory(dir=paths.state_dir) as tmp:
        report = mirror_up(paths.repo, deps.target, Path(tmp), deps.restic.snapshots)
        forget_sent(paths, report.sent)
        delete_extras(paths.repo, deps.target, report, forgotten)
    # Saved before the trash is cleared, so a failure there can't skip it.
    keep_forgotten(paths, forgotten & set(deps.target.list("snapshots")))
    return _clear_trash(deps)


def _clear_trash(deps: RunDeps) -> list[str]:
    try:
        left = deps.target.clear_trash()
    except TargetError as error:
        _log.warning("Proton's trash wasn't cleared: %s", error)
        return [_TRASH_WORDS]
    return [_TRASH_WORDS] if left else []


def _remove_leftovers(paths: BackupPaths) -> None:
    """Temporary folders a killed run left. Everything that makes one holds the lock, as we do."""
    for folder in paths.state_dir.glob("tmp*"):
        if folder.is_dir() and not folder.is_symlink():
            shutil.rmtree(folder, ignore_errors=True)


def _is_prune_due(last: str | None, now: datetime) -> bool:
    try:
        return now - datetime.fromisoformat(last) >= PRUNE_EVERY
    except (TypeError, ValueError):
        return True  # never pruned

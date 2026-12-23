"""One run: snapshot, mirror, read back, record, tidy. It decides when a backup counts.

Good means the snapshot holds all it was given, the local repo passes `restic check`, every
repo file is on the target at its size and this run's read-back matched. `last_good_at` moves
only then.
"""

import logging
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from signal_backup.errors import BackupError, TargetError
from signal_backup.private import make_private_dir
from signal_backup.run.deps import NO_TARGET, RunDeps
from signal_backup.run.due import is_due
from signal_backup.run.lock import try_lock
from signal_backup.run.snapshot import current_snapshot
from signal_backup.run.status import read_status, update_status, write_durably
from signal_backup.run.tidy import forget_sent, tidy
from signal_backup.staging import mark_delivered
from signal_backup.target import mirror_up, read_back

BUSY_WORDS = "already running"
_READBACK_UNIT = 1_000_000
_EXIT = {"good": 0, "skipped": 0, "partial": 3, "failed": 1}
_EXIT_BUSY = 4
_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunOutcome:
    """How a run ended, and why in words."""

    result: Literal["good", "partial", "failed", "skipped"]
    words: str


def exit_code(outcome: RunOutcome, if_due: bool) -> int:
    """0 good or nothing to do, 1 failed, 3 partial, 4 another run is going (0 for the timer)."""
    if outcome.words == BUSY_WORDS:
        return 0 if if_due else _EXIT_BUSY
    return _EXIT[outcome.result]


def run_backup(deps: RunDeps, if_due: bool) -> RunOutcome:
    """Back up now, or with `if_due` only if tonight's isn't done.

    Raises:
        BackupError: The state folder or status.json couldn't be used, so nothing is recorded.
    """
    if not deps.paths.state_dir.is_dir():
        make_private_dir(deps.paths.state_dir)
    with try_lock(deps.paths.lock_file) as is_mine:
        if not is_mine:
            return RunOutcome("skipped", BUSY_WORDS)
        now = deps.clock()
        if if_due and not is_due(read_status(deps.paths), now, deps.settings.after_hour):
            return RunOutcome("skipped", "not due")
        return _run(deps, if_due, now)


def _run(deps: RunDeps, if_due: bool, now: datetime) -> RunOutcome:
    target_label = deps.target.label if deps.target else ""
    update_status(deps.paths, last_try_at=now.isoformat(), target=target_label)
    try:
        state = current_snapshot(deps, if_due, now)
        _mirror(deps, now)
        warnings = [*state.get("warnings", []), *_same_drive(deps)]
        # Saved first: once delivered, a part that's gone isn't noticed again.
        update_status(deps.paths, warnings=warnings)
        mark_delivered(deps.paths)
    except Exception as error:  # any failure has to reach status.json, which the brief reads
        words = str(error) if isinstance(error, BackupError) else _unexpected(error)
        _log.error("failed: %s", words)
        update_status(deps.paths, last_error=words)
        return RunOutcome("failed", words)
    outcome = _record(deps, state)
    _log.info("%s: %s", outcome.result, outcome.words)
    update_status(deps.paths, warnings=[*warnings, *tidy(deps, now)])
    return outcome


def _unexpected(error: Exception) -> str:
    _log.exception("an unexpected error")
    return f"{type(error).__name__}: {error}"


def _mirror(deps: RunDeps, now: datetime) -> None:
    if deps.target is None:
        raise TargetError(NO_TARGET)
    paths = deps.paths
    with tempfile.TemporaryDirectory(dir=paths.state_dir) as tmp:
        report = mirror_up(paths.repo, deps.target, Path(tmp), deps.restic.snapshots)
        seen = forget_sent(paths, report.sent)  # kept even if the read-back raises
        budget = deps.settings.readback_mb * _READBACK_UNIT
        seen = read_back(paths.repo, deps.target, seen, budget, Path(tmp), now)
    write_durably(paths.readback_file, seen)


def _record(deps: RunDeps, state: dict) -> RunOutcome:
    """Say in status.json what is now on the target."""
    if state["complete"]:
        update_status(deps.paths, last_good_at=state["snapshot_at"], last_error="")
        return RunOutcome("good", "backed up")
    update_status(deps.paths, last_partial_at=state["snapshot_at"], last_error=state["words"])
    return RunOutcome("partial", state["words"])


def _same_drive(deps: RunDeps) -> list[str]:
    """A folder target that would die with the drive it protects."""
    if deps.settings.target_kind != "folder":
        return []
    try:
        same = os.stat(deps.settings.target_path).st_dev == os.stat(deps.paths.repo_root).st_dev
    except OSError:
        return []  # the mirror just used it; this is only a warning
    return ["the backup folder is on the same drive as the data"] if same else []

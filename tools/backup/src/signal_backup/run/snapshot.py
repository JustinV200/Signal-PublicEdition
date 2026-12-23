"""A run's first half: the snapshot it will put on the target, new or (after a target failure)
the one already made tonight.

run-state.json remembers it: {"v", "snapshot_at", "seq", "complete", "words", "warnings",
"last_prune_at"}.
"""

import shutil
from datetime import datetime

from signal_backup.errors import BackupError, KeyMissing
from signal_backup.key import MISSING_WORDS, read_key
from signal_backup.parts import find_parts, pc_id
from signal_backup.run.deps import RunDeps
from signal_backup.run.due import boundary, is_since
from signal_backup.run.status import read_state, write_durably
from signal_backup.staging import Staging, build_staging

MIN_FREE_BYTES = 5_000_000_000
GROWTH_BYTES = 5_000_000_000
_NAMED = 5
_GROWN_FOLDERS = 3
NO_REPO = "the local backup is gone; bring it back with `backup adopt`"


def current_snapshot(deps: RunDeps, if_due: bool, now: datetime) -> dict:
    """The run-state of a snapshot that is in the local repo and passed `restic check`.

    Raises:
        BackupError: There's no room, key or repo, or restic or staging failed.
    """
    _require_space(deps, MIN_FREE_BYTES)
    _require_repo(deps)
    deps.restic.unlock()  # we hold backup.lock, so any lock in the repo is a dead run's
    state = read_state(deps.paths.run_state_file)
    if if_due and _is_reusable(deps, state, now):
        deps.restic.check()
        return state
    return _take_snapshot(deps, state, now)


def _require_space(deps: RunDeps, needed: int) -> None:
    free = shutil.disk_usage(deps.paths.state_dir).free
    if free < needed:
        raise BackupError(
            f"not enough free space: {free / 1e9:.1f} GB free, {needed / 1e9:.1f} GB needed"
        )


def _require_repo(deps: RunDeps) -> None:
    """A run never makes a repo or a key."""
    has_repo = (deps.paths.repo / "config").exists()
    if not has_repo:
        raise BackupError(NO_REPO)
    try:
        read_key(deps.paths)
    except KeyMissing as error:
        raise KeyMissing(MISSING_WORDS) from error


def _is_reusable(deps: RunDeps, state: dict, now: datetime) -> bool:
    """Whether tonight's snapshot is already made, so only the target failed."""
    since = boundary(now, deps.settings.after_hour)
    if not is_since(state.get("snapshot_at"), since, now):
        return False
    wanted = "nightly" if state.get("complete") else "partial"
    return any(s.seq == state.get("seq") and wanted in s.tags for s in deps.restic.snapshots())


def _take_snapshot(deps: RunDeps, before: dict, now: datetime) -> dict:
    paths = deps.paths
    staging = build_staging(paths, deps.settings, find_parts(paths, deps.settings), now)
    if paths.staging not in staging.roots:
        raise BackupError(
            "[sources] exclude leaves out the backup's own staging folder, so no restore could "
            "read the snapshot"
        )
    snapshots = deps.restic.snapshots()
    if not snapshots:
        _require_space(deps, sum(staging.sizes.values()))
    seq = max((snapshot.seq for snapshot in snapshots), default=0) + 1
    result = deps.restic.backup(staging.roots, staging.exclude_file, pc_id(paths.home), seq)
    deps.restic.check()
    left_out = [*staging.problems, *result.missing]
    if not left_out:
        deps.restic.mark_nightly(seq)
    state = {
        "v": 1,
        "snapshot_at": now.isoformat(),
        "seq": seq,
        "complete": not left_out,
        "words": _left_out_words(left_out),
        "warnings": [*staging.warnings, *_growth(deps, staging, result.added_bytes, snapshots)],
        "last_prune_at": before.get("last_prune_at"),
    }
    write_durably(paths.run_state_file, state)
    write_durably(paths.sizes_file, staging.sizes)
    write_durably(paths.left_out_file, staging.left_out)
    return state


def _left_out_words(left_out: list[str]) -> str:
    if not left_out:
        return ""
    more = len(left_out) - _NAMED
    tail = f", and {more} more" if more > 0 else ""
    return f"backed up, except: {', '.join(left_out[:_NAMED])}{tail}"


def _growth(deps: RunDeps, staging: Staging, added: int, earlier: list) -> list[str]:
    """A warning when a later run adds a lot, naming where it grew."""
    if added <= GROWTH_BYTES or not earlier:
        return []
    last = read_state(deps.paths.sizes_file)
    grown = {folder: size - last.get(folder, 0) for folder, size in staging.sizes.items()}
    top = sorted((f for f in grown if grown[f] > 0), key=lambda f: -grown[f])[:_GROWN_FOLDERS]
    where = f"; mostly {', '.join(top)}" if top else ""
    return [f"this backup grew by {added / 1e9:.0f} GB{where}"]

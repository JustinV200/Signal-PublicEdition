"""`backup status`, `check` and `snapshots`: words about what there is."""

import argparse
import json
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from signal_backup.config import load_settings
from signal_backup.engine import Restic, Snapshot, install_engine, program_path, repo_path
from signal_backup.errors import BackupError
from signal_backup.parts import left_out_lines
from signal_backup.paths import BackupPaths
from signal_backup.private import make_private_dir
from signal_backup.run.deps import local_now, open_restic, pick_target
from signal_backup.run.lock import try_lock
from signal_backup.run.openkey import key_for
from signal_backup.run.retention import stored_bytes
from signal_backup.run.status import read_state, read_status
from signal_backup.target import Target, read_back_bytes

MISSED_AFTER = timedelta(hours=36)
_CLOCK_SLACK = timedelta(hours=1)
_COMMAND = "uv run --project tools/backup --frozen --no-sync backup"
# What `restic snapshots` needs of a repo.
_LISTING_KINDS = ("config", "keys", "snapshots")


def status(paths: BackupPaths, args: argparse.Namespace) -> int:
    """Print the status in words."""
    found = read_status(paths)
    seen = read_state(paths.readback_file)
    done, total = read_back_bytes(paths.repo, seen)
    lines = [
        f"Target: {found['target'] or 'not set'}",
        f"Last good backup: {found['last_good_at'] or 'never'}",
        f"Last backup with files left out: {found['last_partial_at'] or 'never'}",
        f"Last try: {found['last_try_at'] or 'never'}",
        f"Last error: {found['last_error'] or 'none'}",
        *(f"Warning: {warning}" for warning in found["warnings"]),
        f"{done / 1e9:.1f} of {total / 1e9:.1f} GB read back so far",
        _stored_line(paths),
    ]
    if not found["key_copied"]:
        lines.append("Key: no copy off this PC is confirmed (run `backup key show`)")
    print("\n".join([*lines, *left_out_lines(paths.left_out_file)]))
    return 0


def _stored_line(paths: BackupPaths) -> str:
    try:
        stored = f"Stored: {stored_bytes(paths.repo) / 1e9:.1f}"
        return f"{stored} of {load_settings(paths).cap_gb} GB"
    except (BackupError, OSError) as error:
        return f"Stored: not known ({error})"


def check(paths: BackupPaths, args: argparse.Namespace) -> int:
    """One JSON line for `setup status`. Exit 1 when a backup is overdue."""
    if not load_settings(paths).target_path:
        words, fix, command = "no backup target is set", "Choose one.", "target set"
    else:
        words = _missed_words(read_status(paths), local_now())
        fix, command = "Run `backup status` to see what is wrong.", "status"
    if not words:
        print(json.dumps({"words": "set up, a good backup is not overdue"}))
        return 0
    print(json.dumps({"words": words, "fix": fix, "command": f"{_COMMAND} {command}"}))
    return 1


def _missed_words(found: dict, now: datetime) -> str:
    """Why the backup is overdue, or "": the rule the brief uses."""
    times = []
    for key in ("last_good_at", "set_up_at"):
        try:
            times.append(datetime.fromisoformat(found[key]))
        except (TypeError, ValueError):
            continue
    if not times:
        return "not set up"
    newest = max(times)
    if newest - now > _CLOCK_SLACK:
        return "the last good backup is dated in the future"
    return "no good backup for over 36 hours" if now - newest > MISSED_AFTER else ""


def snapshots(paths: BackupPaths, args: argparse.Namespace) -> int:
    """List the local snapshots, or the target's."""
    if args.source == "local":
        _print(open_restic(paths).snapshots())
        return 0
    _list_target(paths, args)
    return 0


def _list_target(paths: BackupPaths, args: argparse.Namespace) -> None:
    """The target's snapshots. Works on a new PC: nothing need be in .state, and no key saved."""
    if not paths.state_dir.is_dir():
        make_private_dir(paths.state_dir)
    program = program_path(paths, "restic")
    if not program.is_file():
        program = install_engine(paths, "restic")
    target, _, hint = pick_target(paths, args.pc, "snapshots --from target")
    if hint:
        print(hint)
    # The lock: a run clears away temporary folders in .state.
    with try_lock(paths.lock_file) as is_mine:
        if not is_mine:
            raise BackupError("a backup or restore is running; try again when it's done")
        with tempfile.TemporaryDirectory(dir=paths.state_dir) as folder:
            listing = Path(folder) / "repo"
            listing.mkdir()
            _fetch_listing(target, listing)
            key = key_for(paths, program, listing, args.key_file, Path(folder), hint)
            _print(Restic(program, listing, key).snapshots())


def _fetch_listing(target: Target, into: Path) -> None:
    for folder in ("data", "index", "keys", "snapshots", "locks"):
        (into / folder).mkdir()
    for kind in _LISTING_KINDS:
        names = sorted(target.list(kind))
        target.download(kind, names, into / "fetching")
        for name in names:
            (into / "fetching" / name).replace(repo_path(into, kind, name))


def _print(found: list[Snapshot]) -> None:
    for snapshot in found:
        tags = " ".join(t for t in snapshot.tags if not t.startswith("seq-"))
        print(f"{snapshot.seq:>5}  {snapshot.time[:19]}  {tags:<8} {snapshot.id[:8]}")
    if not found:
        print("no snapshots")

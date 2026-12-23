"""Make a snapshot and work out what it left out: restic's own word isn't enough."""

import os
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from signal_backup import proc
from signal_backup.engine.left_out import left_out
from signal_backup.engine.restic_run import EXIT_UNREADABLE, ResticRunner, json_lines
from signal_backup.errors import BackupError
from signal_backup.parts import Excludes

BACKUP_TIMEOUT_S = 22 * 3600.0  # the scheduled task is stopped at 23 h
RETRY_WAIT_S = 60.0
UNNAMED = "a file restic didn't name"
_GONE = " does not exist, skipping"


@dataclass(frozen=True)
class BackupResult:
    """One snapshot, the bytes it added and the paths that should be in it and aren't."""

    snapshot_id: str
    added_bytes: int
    missing: tuple[str, ...]


@dataclass(frozen=True)
class Request:
    """What to back up, and under which names."""

    roots: list[Path]
    exclude_file: Path
    pc_id: str
    seq: int


@dataclass(frozen=True)
class _Attempt:
    snapshot_id: str
    added_bytes: int
    failed: list[str]  # named by restic and still there
    unexplained: bool  # an error without a path, or exit 3 with none at all


def _attempt(runner: ResticRunner, request: Request, excludes: Excludes) -> _Attempt:
    # restic takes a file it's handed even when a pattern names it, so dropped roots stay here;
    # left_out then names them.
    roots = [r for r in request.roots if os.path.lexists(r) and not excludes.rejects(r)]
    with tempfile.TemporaryDirectory() as folder:  # outside staging, which is being read
        listing = Path(folder) / "roots"
        listing.write_bytes(b"".join(str(root).encode("utf-8") + b"\0" for root in roots))
        args = [
            "backup",
            *("--files-from-raw", str(listing)),
            *("--exclude-file", str(request.exclude_file)),
            *("--host", request.pc_id, "--tag", "partial", "--tag", f"seq-{request.seq}"),
            *("--group-by", "host", "--pack-size", "64", "--read-concurrency", "2", "--quiet"),
        ]
        done = runner.run(args, BACKUP_TIMEOUT_S, ok=(0, EXIT_UNREADABLE))
    return _read_attempt(done)


def _read_attempt(done: proc.Done) -> _Attempt:
    messages = list(json_lines(done.out + "\n" + done.err))
    summary = next((m for m in messages if m.get("message_type") == "summary"), None)
    if summary is None or "snapshot_id" not in summary:
        raise BackupError("restic made no snapshot")
    errors = [m for m in messages if m.get("message_type") == "error"]
    named = [str(m["item"]) for m in errors if m.get("item")]
    unnamed = len(named) < len(errors)
    named += [
        line.removesuffix(_GONE).removeprefix("Warning: ")
        for line in (done.out + "\n" + done.err).splitlines()
        if line.endswith(_GONE)
    ]
    return _Attempt(
        summary["snapshot_id"],
        int(summary.get("data_added_packed", summary.get("data_added", 0))),
        [path for path in named if os.path.lexists(path)],
        unnamed or (done.code == EXIT_UNREADABLE and not named),
    )


def make_snapshot(
    runner: ResticRunner,
    request: Request,
    *,
    sleep: Callable[[float], None],
    listing: Callable[[str], Iterable[tuple[str, str]]],
) -> BackupResult:
    """Back up, try once more if something couldn't be read, then compare with the listing.

    Args:
        listing: Gives (type, path) of everything in a snapshot.

    Raises:
        BackupError: No snapshot was made.
    """
    excludes = Excludes.from_file(request.exclude_file)
    attempt = _attempt(runner, request, excludes)
    if attempt.failed:
        sleep(RETRY_WAIT_S)
        second = _attempt(runner, request, excludes)
        runner.run(["forget", attempt.snapshot_id], BACKUP_TIMEOUT_S)
        attempt = second
    missing = attempt.failed + left_out(request.roots, excludes, listing(attempt.snapshot_id))
    if attempt.unexplained:
        missing.append(UNNAMED)
    unique = tuple(dict.fromkeys(missing))
    return BackupResult(attempt.snapshot_id, attempt.added_bytes, unique)

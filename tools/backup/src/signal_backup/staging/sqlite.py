"""Copy live SQLite databases through SQLite, so the snapshot never holds a torn one."""

import sqlite3
import time
from contextlib import closing
from pathlib import Path

from signal_backup.errors import BackupError

_HEADER = b"SQLite format 3\x00"
# The header's "file format write version": 2 means write-ahead log.
_WRITE_VERSION_BYTE = 18
_WAL_VERSION = b"\x02"
BUSY_TIMEOUT_S = 30.0
# A whole copy, however busy; a database another process keeps locked would hang it for ever.
COPY_DEADLINE_S = 600.0
_SIDE_SUFFIXES = ("-wal", "-shm", "-journal")


def wants_copy(rel: Path, path: Path, part_id: str) -> bool:
    """Whether this candidate is a database that may change under restic.

    Saved results (life/, .scratch, the nested worktrees) are only copied while SQLite has a
    write-ahead log or journal beside them.

    Args:
        rel: The path within its part.
    """
    parts = rel.parts
    at_rest = (
        (part_id == "signal" and parts[0] == "life")
        or ".scratch" in parts
        or any(pair == (".claude", "worktrees") for pair in zip(parts, parts[1:], strict=False))
    )
    if at_rest and not any(_beside(path, suffix).exists() for suffix in ("-wal", "-journal")):
        return False
    try:
        with path.open("rb") as file:
            return file.read(len(_HEADER)) == _HEADER
    except OSError:
        return False  # restic meets the same error and names the file


def _beside(path: Path, suffix: str) -> Path:
    return path.with_name(path.name + suffix)


def live_files(path: Path) -> list[Path]:
    """The database and the files SQLite keeps beside it."""
    return [path, *(_beside(path, suffix) for suffix in _SIDE_SUFFIXES)]


def copy_database(source: Path, target: Path) -> None:
    """Copy a database that may be in use, opening it read-only, and check the copy.

    Opening a closed write-ahead-log database read-only would leave empty -wal and -shm files
    beside it, so that one case is read as `immutable` (no locks, nothing written). If someone
    opened it meanwhile, the copy is made again the ordinary way.

    Raises:
        BackupError: It couldn't be copied, or the copy fails SQLite's quick check.
    """
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if not (_is_closed_wal(source) and _copy_unlocked(source, target)):
            target.unlink(missing_ok=True)
            _copy(source, target, "mode=ro")
    except (sqlite3.Error, OSError, BackupError) as error:
        target.unlink(missing_ok=True)
        raise BackupError(f"couldn't copy the database {source}: {error}") from error


def _is_closed_wal(source: Path) -> bool:
    """A database in write-ahead-log mode with no log beside it: nobody has it open."""
    with source.open("rb") as file:
        header = file.read(_WRITE_VERSION_BYTE + 1)
    is_wal = header[_WRITE_VERSION_BYTE:] == _WAL_VERSION
    return is_wal and not _beside(source, "-wal").exists()


def _copy_unlocked(source: Path, target: Path) -> bool:
    """Copy without locks; False if the database was touched, so the copy can't be trusted."""
    before = source.stat()
    try:
        _copy(source, target, "mode=ro&immutable=1")
        failure = None
    except (sqlite3.Error, BackupError) as error:
        failure = error
    after = source.stat()
    touched = _beside(source, "-wal").exists() or (before.st_mtime_ns, before.st_size) != (
        after.st_mtime_ns,
        after.st_size,
    )
    if failure and not touched:
        raise failure
    return not touched


def _copy(source: Path, target: Path, options: str) -> None:
    deadline = time.monotonic() + COPY_DEADLINE_S

    def give_up_in_time(status: int, remaining: int, total: int) -> None:
        if time.monotonic() > deadline:
            raise BackupError("it stayed locked")

    uri = f"{source.as_uri()}?{options}"
    with (
        closing(sqlite3.connect(uri, uri=True, timeout=BUSY_TIMEOUT_S)) as live,
        closing(sqlite3.connect(target)) as copy,
    ):
        live.backup(copy, pages=1000, progress=give_up_in_time)
        verdict = copy.execute("PRAGMA quick_check").fetchone()[0]
    if verdict != "ok":
        raise BackupError(f"the copy is damaged: {verdict}")

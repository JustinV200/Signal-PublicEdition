"""Open `events.db`: owner-only, WAL, and a broken file is moved aside.

Part of events/store. The feed is a local cache of what happened, so a database that can't be
read is renamed and a new one (with a new feed id, which resets every cursor) takes its place.
"""

import logging
import secrets
import sqlite3
import time
from pathlib import Path

from signal_rooms.owner_only import restrict_to_owner

log = logging.getLogger(__name__)

SCHEMA_VERSION = "1"
_SIDE_FILES = ("", "-wal", "-shm")
_TABLES = frozenset({"meta", "events", "seen", "rooms", "marks", "conflicts", "briefed", "trimmed"})
_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(name TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS events(
    seq INTEGER PRIMARY KEY AUTOINCREMENT, room TEXT, kind TEXT, who TEXT, ts INTEGER,
    seen_at INTEGER, data TEXT, thread TEXT, brief INTEGER, key TEXT,
    withdrawn INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS events_group ON events(room, kind, seq);
CREATE INDEX IF NOT EXISTS events_brief ON events(brief, seq);
CREATE TABLE IF NOT EXISTS trimmed(room TEXT, kind TEXT, seq INTEGER, PRIMARY KEY(room, kind));
CREATE TABLE IF NOT EXISTS briefed(room TEXT, kind TEXT, seen_at INTEGER);
CREATE TABLE IF NOT EXISTS seen(room TEXT, key TEXT, PRIMARY KEY(room, key));
CREATE TABLE IF NOT EXISTS rooms(
    room TEXT PRIMARY KEY, since INTEGER, mode TEXT, owner TEXT, ended INTEGER);
CREATE TABLE IF NOT EXISTS marks(room TEXT, thread TEXT, seq INTEGER, PRIMARY KEY(room, thread));
CREATE TABLE IF NOT EXISTS conflicts(
    room TEXT, repo TEXT, other TEXT, shared TEXT, PRIMARY KEY(room, repo, other));
"""


def open_database(path: Path) -> sqlite3.Connection:
    """The feed's database, created when missing.

    Raises:
        OSError: the file couldn't be created or moved.
        sqlite3.OperationalError: it is locked or the disk refused (never moved aside for this).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        return _connect(path)
    except sqlite3.OperationalError:
        raise
    except sqlite3.DatabaseError as error:
        log.warning("events: %s is unreadable (%s); starting a new feed", path, error)
        _move_aside(path)
        return _connect(path)


def _connect(path: Path) -> sqlite3.Connection:
    """Lock the file down, open it, and check it is sound and has (or gets) the schema.

    Removed text is overwritten on disk (`secure_delete`); `MarkStore.scrub` clears the WAL.
    """
    path.touch(exist_ok=True)
    restrict_to_owner(path)  # before any row is written
    db = sqlite3.connect(path, check_same_thread=False)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA secure_delete=ON")
        if db.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("failed its integrity check")
        _check_or_create(db)
    except sqlite3.Error:
        db.close()  # or Windows can't rename the file
        raise
    for suffix in _SIDE_FILES[1:]:  # WAL files would otherwise keep the folder's permissions
        side = path.with_name(path.name + suffix)
        if side.exists():
            restrict_to_owner(side)
    return db


def _check_or_create(db: sqlite3.Connection) -> None:
    """Make a new database's tables; refuse one that isn't ours."""
    found = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not found:
        with db:
            db.executescript(_SCHEMA)
            db.executemany(
                "INSERT INTO meta VALUES (?, ?)",
                [("schema", SCHEMA_VERSION), ("feed", secrets.token_hex(4))],
            )
        return
    if not found >= _TABLES:
        raise sqlite3.DatabaseError("missing tables")
    meta = dict(db.execute("SELECT name, value FROM meta"))
    if meta.get("schema") != SCHEMA_VERSION or "feed" not in meta:
        raise sqlite3.DatabaseError("wrong schema version")


def _move_aside(path: Path) -> None:
    """Rename the database and its side files to `<name>.bad-<unix time>`."""
    stamp = f".bad-{int(time.time())}"
    for suffix in _SIDE_FILES:
        file = path.with_name(path.name + suffix)
        if file.exists():
            file.replace(file.with_name(file.name + stamp))

"""connect: open desk.db with the settings every caller needs (WAL, foreign keys, Row rows)."""

import sqlite3
from pathlib import Path

# How long a writer waits on a lock held by another connection before failing.
BUSY_TIMEOUT_S = 10.0
# SQLite's name for a private in-memory database (used by `check`, which writes nothing).
IN_MEMORY = ":memory:"


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Open (creating if needed) the SQLite file in WAL mode with foreign keys on.

    WAL lets the console read while the daemon writes. Autocommit is off in the
    sqlite3 default way: callers commit, or use the connection as a context manager.

    Args:
        db_path: The database file (its folder is created if missing), or IN_MEMORY.

    Returns:
        The open connection (rows are sqlite3.Row).

    Raises:
        sqlite3.Error: The file can't be opened.
    """
    if db_path != IN_MEMORY:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=BUSY_TIMEOUT_S)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    return connection

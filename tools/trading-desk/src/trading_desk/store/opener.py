"""open_db: connect to desk.db and migrate it; the daemon's one way in."""

import sqlite3
from pathlib import Path

from trading_desk.store.connection import connect
from trading_desk.store.migrate import apply_migrations


def open_db(db_path: Path | str) -> sqlite3.Connection:
    """Connect to desk.db and bring it to the latest schema.

    Args:
        db_path: The database file (".state/desk.db" in normal use, ":memory:" for checks).

    Returns:
        The open, migrated connection.

    Raises:
        sqlite3.Error: The file can't be opened or a migration failed.
        ValueError: The database is newer than this code.
    """
    connection = connect(db_path)
    try:
        apply_migrations(connection)
    except BaseException:
        connection.close()
        raise
    return connection

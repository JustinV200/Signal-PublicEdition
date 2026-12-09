"""backup_db: the nightly copy of desk.db to .state/backups/desk-YYYY-MM-DD.db (spec section 9)."""

import sqlite3
from datetime import date
from pathlib import Path

from trading_desk.store.connection import connect


def backup_db(db_path: Path, backups_dir: Path, day: date) -> Path:
    """Copy the live database with SQLite's online backup API (safe while the daemon writes).

    A second backup on the same day overwrites that day's file.

    Args:
        db_path: desk.db.
        backups_dir: Where backups go; created if missing.
        day: The date in the file name (the caller's "today", so tests can pin it).

    Returns:
        The backup file's path.

    Raises:
        FileNotFoundError: db_path doesn't exist (nothing to back up).
        sqlite3.Error: The copy failed.
    """
    if not db_path.is_file():
        raise FileNotFoundError(f"no database to back up at {db_path}")
    backups_dir.mkdir(parents=True, exist_ok=True)
    target = backups_dir / f"desk-{day.isoformat()}.db"
    source = connect(db_path)
    try:
        destination = sqlite3.connect(target)
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()
    return target

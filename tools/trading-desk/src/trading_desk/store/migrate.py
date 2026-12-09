"""Numbered SQL migrations (store/migrations/NNNN_name.sql), applied in order at start.

The applied version lives in schema_version. Each migration runs in one
transaction with its version bump, so a failure leaves the database at the last
good version. Never edit a shipped migration; add the next number instead.
"""

import re
import sqlite3
from importlib import resources

MIGRATIONS_PACKAGE = "trading_desk.store.migrations"
_MIGRATION_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


def available_migrations() -> list[tuple[int, str]]:
    """Every (version, sql) shipped with the package, in version order.

    Raises:
        ValueError: Two files share a version number, or the numbers have a gap.
    """
    found: dict[int, str] = {}
    for entry in resources.files(MIGRATIONS_PACKAGE).iterdir():
        match = _MIGRATION_NAME.match(entry.name)
        if not match:
            continue
        version = int(match.group(1))
        if version in found:
            raise ValueError(f"two migrations numbered {version:04d}")
        found[version] = entry.read_text(encoding="utf-8")
    if sorted(found) != list(range(1, len(found) + 1)):
        raise ValueError(f"migration numbers must run 1..N with no gaps, got {sorted(found)}")
    return sorted(found.items())


def latest_version() -> int:
    """The newest migration number shipped with the package."""
    migrations = available_migrations()
    return migrations[-1][0] if migrations else 0


def current_version(connection: sqlite3.Connection) -> int:
    """The version the database is at (0 when no migration has run)."""
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_version'"
    ).fetchone()
    if not exists:
        return 0
    row = connection.execute("SELECT MAX(version) FROM schema_version").fetchone()
    return row[0] or 0


def apply_migrations(connection: sqlite3.Connection) -> int:
    """Apply every migration newer than the database's version. Safe to call again.

    Args:
        connection: An open desk.db connection (see connect()).

    Returns:
        The version the database is at afterwards.

    Raises:
        sqlite3.Error: A migration failed; its changes are rolled back.
        ValueError: The database is newer than this code (a downgrade).
    """
    connection.execute(
        "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied TEXT)"
    )
    connection.commit()
    version = current_version(connection)
    migrations = available_migrations()
    if migrations and version > migrations[-1][0]:
        raise ValueError(f"desk.db is at version {version}, newer than this code")
    for number, sql in migrations:
        if number > version:
            _apply(connection, number, sql)
    return current_version(connection)


def _apply(connection: sqlite3.Connection, number: int, sql: str) -> None:
    """Run one migration and record it in the same transaction."""
    # executescript commits any open transaction first, so BEGIN/COMMIT go in the script
    # itself; on an error the script stops and we roll the partial work back.
    script = (
        f"BEGIN;\n{sql}\n;"
        f"INSERT INTO schema_version (version, applied) VALUES ({number}, datetime('now'));\n"
        "COMMIT;"
    )
    try:
        connection.executescript(script)
    except sqlite3.Error:
        connection.rollback()
        raise

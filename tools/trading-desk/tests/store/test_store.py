"""desk.db: migrations are idempotent and the nightly backup is a readable copy."""

import sqlite3
from datetime import date
from pathlib import Path

import pytest

from trading_desk.store import apply_migrations, backup_db, current_version, latest_version, open_db

CORE_TABLES = {
    "books",
    "trades",
    "theses",
    "cadence_overrides",
    "alerts",
    "orders_log",
    "equity_marks",
}


def test_migrations_apply_once_and_rerun_cleanly(tmp_path: Path) -> None:
    db_path = tmp_path / ".state" / "desk.db"
    connection = open_db(db_path)
    assert apply_migrations(connection) == latest_version()
    connection.close()
    reopened = open_db(db_path)
    tables = {row[0] for row in reopened.execute("SELECT name FROM sqlite_master")}
    applied = reopened.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0]
    assert tables >= CORE_TABLES
    assert current_version(reopened) == latest_version() == applied
    assert reopened.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    reopened.close()


def test_client_order_id_is_unique(tmp_path: Path) -> None:
    # A retried order must reuse its client_order_id, and the DB must refuse a second row.
    connection = open_db(tmp_path / "desk.db")
    connection.execute(
        "INSERT INTO books (name, mode, pot_cents, preset) VALUES ('a', 'paper', 10000, 'x')"
    )
    insert = (
        "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id)"
        " VALUES (1, 'SPY', 'etf', 'buy', '1', 'td-1')"
    )
    connection.execute(insert)
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(insert)
    connection.close()


def test_backup_is_a_readable_copy(tmp_path: Path) -> None:
    db_path = tmp_path / "desk.db"
    connection = open_db(db_path)
    with connection:
        connection.execute(
            "INSERT INTO books (name, mode, pot_cents, preset)"
            " VALUES ('a', 'paper', 10000, 'balanced')"
        )
    target = backup_db(db_path, tmp_path / "backups", date(2026, 12, 7))
    connection.close()
    assert target.name == "desk-2026-12-07.db"
    copy = sqlite3.connect(target)
    assert copy.execute("SELECT name FROM books").fetchall() == [("a",)]
    copy.close()

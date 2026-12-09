"""sync_books: make desk.db's books table match config.toml's [[books]] at start.

Config owns a book's mode, pot and preset, so those are rewritten on every sync. The
set-aside and the next big-win level are the desk's own running state (winnings moved
aside, the re-arming big-win text, spec 7.2/7.12): config only seeds them when the row
is first created and they are never overwritten after that.
"""

import sqlite3
from decimal import Decimal

from trading_desk.books.cents import to_cents
from trading_desk.config import Book, Settings

ONE_HUNDRED = Decimal(100)


def sync_books(db: sqlite3.Connection, settings: Settings) -> dict[str, int]:
    """Insert missing books and refresh mode/pot/preset on existing ones. Idempotent.

    Args:
        db: desk.db.
        settings: The loaded config.

    Returns:
        Book name -> books.id for every configured book. Rows of books no longer in
        config are left as they are (their trades still point at them).
    """
    with db:
        for book in settings.books:
            db.execute(
                "INSERT INTO books (name, mode, pot_cents, set_aside_cents, preset, "
                "big_win_next_cents) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (name) DO UPDATE "
                "SET mode = excluded.mode, pot_cents = excluded.pot_cents, "
                "preset = excluded.preset",
                (
                    book.name,
                    book.mode,
                    to_cents(book.pot),
                    to_cents(book.set_aside),
                    book.preset,
                    to_cents(_first_big_win(book, settings.big_win_threshold_pct)),
                ),
            )
    names = [book.name for book in settings.books]
    marks = ", ".join("?" * len(names))
    rows = db.execute(f"SELECT id, name FROM books WHERE name IN ({marks})", names).fetchall()
    return {row["name"]: row["id"] for row in rows}


def _first_big_win(book: Book, threshold_pct: float) -> Decimal:
    """Equity at which the first big-win text fires: the pot plus threshold_pct of it."""
    return book.pot + book.pot * Decimal(str(threshold_pct)) / ONE_HUNDRED

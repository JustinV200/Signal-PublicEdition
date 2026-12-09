"""sync_books: idempotent, config owns mode/pot/preset, the desk owns set-aside."""

from dataclasses import replace
from decimal import Decimal as D

from trading_desk.books import sync_books
from trading_desk.store import IN_MEMORY, open_db


def test_sync_is_idempotent_and_keeps_desk_state(settings):
    db = open_db(IN_MEMORY)
    ids = sync_books(db, settings)
    db.execute("UPDATE books SET set_aside_cents = 500, big_win_next_cents = 1 WHERE id = ?",
               (ids["aggressive"],))  # fmt: skip
    first = settings.books[0]
    changed = replace(settings, books=(replace(first, pot=D("250.50"), preset="balanced"),))

    assert sync_books(db, changed) == {"aggressive": ids["aggressive"]}
    row = db.execute("SELECT * FROM books WHERE id = ?", (ids["aggressive"],)).fetchone()
    assert (row["pot_cents"], row["preset"]) == (25050, "balanced")
    assert (row["set_aside_cents"], row["big_win_next_cents"]) == (500, 1)
    assert db.execute("SELECT COUNT(*) FROM books").fetchone()[0] == 2
    # A fresh book's first big-win level is pot + [big_win] pct (50%) of it.
    other = db.execute("SELECT big_win_next_cents FROM books WHERE name = 'conservative'")
    assert other.fetchone()[0] == 1_500_000

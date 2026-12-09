"""Write back what a snapshot or a guard decision says about a book's risk state: its
equity marks (day-open, peak) and its drawdown-halt flag. build_ledger reads them back.

equity_marks rows: a day_open mark's ts is the ET trading day ("2026-12-07"), one per
day; a peak mark's ts is the UTC time it was set, and the ledger takes the highest.
"""

import sqlite3
from datetime import UTC, datetime

from trading_desk.books.cents import to_cents
from trading_desk.books.days import trading_day
from trading_desk.books.ledger import DAY_OPEN, PEAK
from trading_desk.guards import BookState


def record_marks(db: sqlite3.Connection, book_id: int, state: BookState, now: datetime) -> None:
    """Persist the marks after a snapshot. Call it after every snapshot.

    At the first snapshot of a new ET day there is no day-open mark yet, so it is stored
    as the higher of state.day_open_equity (Alpaca's last_equity, yesterday's 4 pm close)
    and state.equity. Taking the higher keeps it strict: crypto gains made between the
    close and midnight, or a last_equity gone stale, never become loss room. Later calls
    that day leave it alone. A state.peak_equity above the stored peak (the snapshot
    counts a new high at once) is stored as the new peak.

    Args:
        db: desk.db.
        book_id: The books row.
        state: The snapshot's BookState.
        now: Timezone-aware time: the same `now` passed to build_ledger for this snapshot.

    Raises:
        ValueError: now is naive.
    """
    day = trading_day(now).isoformat()
    with db:
        has_day_open = db.execute(
            "SELECT 1 FROM equity_marks WHERE book_id = ? AND kind = ? AND ts = ?",
            (book_id, DAY_OPEN, day),
        ).fetchone()
        if not has_day_open:
            day_open = max(state.day_open_equity, state.equity)
            _insert_mark(db, (book_id, day, to_cents(day_open), DAY_OPEN))
        stored_peak = db.execute(
            "SELECT MAX(equity_cents) FROM equity_marks WHERE book_id = ? AND kind = ?",
            (book_id, PEAK),
        ).fetchone()[0]
        peak = to_cents(state.peak_equity)
        if stored_peak is None or peak > stored_peak:
            _insert_mark(db, (book_id, now.astimezone(UTC).isoformat(), peak, PEAK))


def set_halted(db: sqlite3.Connection, book_id: int, is_halted: bool) -> None:
    """Set or clear the book's drawdown-halt flag (set on a decision's halt_book)."""
    with db:
        db.execute("UPDATE books SET halted = ? WHERE id = ?", (int(is_halted), book_id))


def _insert_mark(db: sqlite3.Connection, values: tuple[int, str, int, str]) -> None:
    """One equity_marks row: (book_id, ts, equity_cents, kind)."""
    db.execute(
        "INSERT INTO equity_marks (book_id, ts, equity_cents, kind) VALUES (?, ?, ?, ?)", values
    )

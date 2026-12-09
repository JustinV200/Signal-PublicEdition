"""build_ledger: a book's desk.db values as the broker's BookLedger (the part of the
guards' BookState Alpaca can't know). Read fresh before every snapshot/place."""

import sqlite3
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from trading_desk.books.cents import from_cents
from trading_desk.books.days import trading_day
from trading_desk.broker import BookLedger

# orders_log statuses after which an opening order no longer reserves pot: Alpaca's final
# statuses except replaced (a hand-replaced leg stays reserved, failing safe), plus the
# desk's own failed.
SETTLED_STATUSES = ("filled", "canceled", "rejected", "failed", "expired")
ORDER_CAP_WINDOW = timedelta(hours=1)
DAY_OPEN, PEAK = "day_open", "peak"
REALIZED_SQL = (
    "SELECT SUM(pnl_cents) FROM trades WHERE book_id = ? AND closed IS NOT NULL "
    "AND pnl_cents IS NOT NULL"
)
PEAK_SQL = f"SELECT MAX(equity_cents) FROM equity_marks WHERE book_id = ? AND kind = '{PEAK}'"


def build_ledger(db: sqlite3.Connection, book_id: int, now: datetime) -> BookLedger:
    """The book's ledger as of now.

    Args:
        db: desk.db.
        book_id: The books row (from sync_books).
        now: Timezone-aware current time; picks today's ET day-open mark and the
            orders-per-hour window.

    Returns:
        The ledger. day_open_equity is None until today's mark is recorded (the snapshot
        then uses Alpaca's last_equity); peak_equity is None before any peak mark.

    Raises:
        ValueError: No such book, or now is naive.
    """
    book = db.execute(
        "SELECT pot_cents, set_aside_cents, halted FROM books WHERE id = ?", (book_id,)
    ).fetchone()
    if book is None:
        raise ValueError(f"no book with id {book_id} in desk.db")
    day_open = db.execute(
        "SELECT equity_cents FROM equity_marks WHERE book_id = ? AND kind = ? AND ts = ? "
        "ORDER BY id DESC LIMIT 1",
        (book_id, DAY_OPEN, trading_day(now).isoformat()),
    ).fetchone()
    return BookLedger(
        pot=from_cents(book["pot_cents"]),
        realized_pnl=from_cents(_scalar(db, REALIZED_SQL, book_id) or 0),
        set_aside=from_cents(book["set_aside_cents"]),
        day_open_equity=from_cents(day_open[0]) if day_open else None,
        peak_equity=_optional_cents(_scalar(db, PEAK_SQL, book_id)),
        pending_entry_cost=_pending_entry_cost(db, book_id),
        orders_last_hour=orders_since(db, book_id, now - ORDER_CAP_WINDOW),
        halted=bool(book["halted"]),
    )


def _scalar(db: sqlite3.Connection, sql: str, book_id: int) -> int | None:
    """The one value a single-row aggregate query returns (None when it found nothing)."""
    return db.execute(sql, (book_id,)).fetchone()[0]


def _optional_cents(cents: int | None) -> Decimal | None:
    """from_cents, passing None through."""
    return None if cents is None else from_cents(cents)


def _pending_entry_cost(db: sqlite3.Connection, book_id: int) -> Decimal:
    """Sum of est_cost over the book's unsettled opening legs. An opening leg is one with
    a trades row under its client_order_id (place() writes one only for opening legs);
    adopted orders have neither a trades row nor an est_cost, so they don't count."""
    marks = ", ".join("?" * len(SETTLED_STATUSES))
    rows = db.execute(
        "SELECT o.est_cost FROM orders_log o JOIN trades t "
        "ON t.client_order_id = o.client_order_id WHERE o.book_id = ? "
        f"AND o.est_cost IS NOT NULL AND o.status NOT IN ({marks})",
        (book_id, *SETTLED_STATUSES),
    ).fetchall()
    return sum((Decimal(row[0]) for row in rows), Decimal(0))


def orders_since(db: sqlite3.Connection, book_id: int, since: datetime) -> int:
    """Orders the desk sent for the book since `since`, any status (adopted ones weren't
    sent by it). The orders-per-hour cap and the daemon's daily summary count these.

    submitted_at is ISO-8601 UTC text from datetime.isoformat(), so a text compare
    against the same format orders correctly.
    """
    row = db.execute(
        "SELECT COUNT(*) FROM orders_log WHERE book_id = ? AND adopted = 0 AND submitted_at >= ?",
        (book_id, since.astimezone(UTC).isoformat()),
    ).fetchone()
    return int(row[0])

"""build_ledger: pending entry cost, realized P&L, orders per hour and the halt flag."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

from trading_desk.books import build_ledger, set_halted, sync_books
from trading_desk.store import IN_MEMORY, open_db

NOW = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)

# (status, est_cost, is_opening, adopted, minutes ago): only unsettled opening legs count.
ORDERS = [
    ("accepted", "100", True, 0, 5),
    ("new", "20.5", True, 0, 30),
    ("partially_filled", "1", True, 0, 90),
    ("filled", "1000", True, 0, 10),
    ("canceled", "1000", True, 0, 10),
    ("rejected", "1000", True, 0, 10),
    ("failed", "1000", True, 0, 10),
    ("expired", "1000", True, 0, 10),
    ("accepted", "1000", False, 0, 10),  # a close: no trades row
    ("adopted:new", None, False, 1, 10),
]


def _add_order(db, book_id, index, order):
    status, cost, is_opening, adopted, minutes = order
    cid = f"cid-{index}"
    submitted = (NOW - timedelta(minutes=minutes)).isoformat()
    db.execute(
        "INSERT INTO orders_log (book_id, client_order_id, symbol, side, qty, submitted_at, "
        "status, est_cost, adopted) VALUES (?, ?, 'X', 'buy', '1', ?, ?, ?, ?)",
        (book_id, cid, submitted, status, cost, adopted),
    )
    if is_opening:
        db.execute(
            "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id) "
            "VALUES (?, 'X', 'equity', 'buy', '1', ?)",
            (book_id, cid),
        )


def test_ledger_reads_the_book(settings):
    db = open_db(IN_MEMORY)
    book_id = sync_books(db, settings)["aggressive"]
    for index, order in enumerate(ORDERS):
        _add_order(db, book_id, index, order)
    db.execute("UPDATE trades SET closed = 'x', pnl_cents = -1234 WHERE client_order_id = 'cid-3'")
    set_halted(db, book_id, True)

    ledger = build_ledger(db, book_id, NOW)

    assert ledger.pending_entry_cost == D("121.5")
    assert ledger.realized_pnl == D("-12.34")
    # Every non-adopted order in the last hour, whatever its status.
    assert ledger.orders_last_hour == 8
    assert (ledger.pot, ledger.set_aside, ledger.halted) == (D(10000), D(0), True)
    assert (ledger.day_open_equity, ledger.peak_equity) == (None, None)

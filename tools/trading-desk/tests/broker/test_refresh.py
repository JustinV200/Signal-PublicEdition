"""refresh_order_statuses: a filled entry stops counting as pending; an unknown one fails,
unless it was already final (a backfill read): that one keeps its status, read once."""

from datetime import UTC, datetime
from decimal import Decimal as D

from trading_desk.books import build_ledger
from trading_desk.broker import refresh_order_statuses

NOW = datetime.now(UTC)


def _pending_leg(broker, cid, cost, status="accepted"):
    """An opening leg as place() records it: orders_log + trades rows, status pending."""
    broker.db.execute(
        "INSERT INTO orders_log (book_id, client_order_id, symbol, side, qty, submitted_at, "
        "status, est_cost) VALUES (?, ?, 'SPY', 'buy', '1', ?, ?, ?)",
        (broker.book_id(), cid, NOW.isoformat(), status, cost),
    )
    broker.db.execute(
        "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id) "
        "VALUES (?, 'SPY', 'equity', 'buy', '1', ?)",
        (broker.book_id(), cid),
    )


def test_refresh_settles_filled_and_unknown_orders(make_broker):
    broker = make_broker("aggressive")
    for cid, cost in (("filled-entry", "100"), ("open-entry", "40"), ("never-sent", "7")):
        _pending_leg(broker, cid, cost)
    # Settled before migration 0006 and unknown to Alpaca now: no order_fills row.
    _pending_leg(broker, "old-filled", "5", status="filled")
    for cid in ("filled-entry", "open-entry"):
        broker.api.submit_order({"client_order_id": cid, "symbol": "SPY", "qty": "1"})
    broker.api.fill("filled-entry")
    assert build_ledger(broker.db, broker.book_id(), NOW).pending_entry_cost == D(147)

    assert refresh_order_statuses(broker, broker.book_id()) == 4
    assert refresh_order_statuses(broker, broker.book_id()) == 1  # only the open entry

    statuses = dict(broker.db.execute("SELECT client_order_id, status FROM orders_log"))
    assert statuses == {
        "filled-entry": "filled",
        "open-entry": "accepted",
        "never-sent": "failed",
        "old-filled": "filled",
    }
    assert build_ledger(broker.db, broker.book_id(), NOW).pending_entry_cost == D(40)

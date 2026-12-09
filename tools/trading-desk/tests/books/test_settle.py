"""settle_trades: trades close with fill-based realized P&L on every close path, partial
closes accumulate, re-runs change nothing, and unfilled entries drop out of the stats."""

from datetime import UTC, datetime

import pytest

from trading_desk.books import settle_trades, source_stats
from trading_desk.broker import refresh_order_statuses
from trading_desk.broker.orders.status import record_answer

NOW = datetime(2026, 12, 8, 16, 0, tzinfo=UTC)
USAGE_OUT_CLOSED = "2026-12-08T15:00:00+00:00"


def _send(broker, cid, side, qty, is_opening=True, bracket=False, instrument="stock"):
    """Record a leg the way place() does (orders_log, plus trades for an opening leg), hand
    it to the fake Alpaca and store the submit answer."""
    db, book_id = broker.db, broker.book_id()
    db.execute(
        "INSERT INTO orders_log (book_id, client_order_id, symbol, side, qty, submitted_at, "
        "status) VALUES (?, ?, 'XYZ', ?, ?, ?, 'pending')",
        (book_id, cid, side, qty, NOW.isoformat()),
    )
    if is_opening:
        db.execute(
            "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id) "
            "VALUES (?, 'XYZ', ?, ?, ?, ?)",
            (book_id, instrument, side, qty, cid),
        )
    db.commit()
    body = {"client_order_id": cid, "symbol": "XYZ", "side": side, "qty": qty}
    order = broker.api.submit_order(body | ({"order_class": "bracket"} if bracket else {}))
    record_answer(db, cid, order)
    return order


def _fill(order, qty, price, minute, status="filled"):
    """Fill an Alpaca order JSON (or bracket leg) in place at 15:<minute> UTC."""
    at = f"2026-12-08T15:{minute:02d}:00Z"
    order |= {"status": status, "filled_qty": qty, "filled_avg_price": price, "filled_at": at}


def _settle(broker):
    """The daemon's read order: refresh statuses, then settle."""
    refresh_order_statuses(broker, broker.book_id())
    settle_trades(broker.db, broker.book_id(), NOW)


def _trade(broker):
    return broker.db.execute(
        "SELECT closed, exit, pnl_cents, unfilled FROM trades WHERE client_order_id = 'entry'"
    ).fetchone()


def _exit_order(broker, entry_side, qty, price):
    """A code stop/target exit or a decider close: an orders_log row with no trades row."""
    close_side = "sell" if entry_side == "buy" else "buy"
    _fill(_send(broker, "close", close_side, qty, is_opening=False), qty, price, 30)


def _bracket_leg(broker, entry_side, qty, price):
    entry = broker.api.orders["entry"]
    _settle(broker)  # entry filled, legs live: the next refresh must still read them
    _fill(entry["legs"][0], qty, price, 30)
    entry["legs"][1]["status"] = "canceled"  # its OCO sibling


def _usage_out(broker, entry_side, qty, price):
    # The usage-out executor marks the trade closed before its close fill is read.
    broker.db.execute("UPDATE trades SET closed = ?", (USAGE_OUT_CLOSED,))
    broker.db.commit()
    _exit_order(broker, entry_side, qty, price)


def _bracket_leg_past_older_lot(broker, entry_side, qty, price):
    """An older open trade in the same symbol: the leg must still close its own trade."""
    _fill(_send(broker, "older", entry_side, qty, bracket=True), qty, "10", 1)
    _bracket_leg(broker, entry_side, qty, price)


def _bracket_leg_then_usage_out(broker, entry_side, qty, price):
    """A leg fills, then usage-out marks the trade closed before any refresh reads it."""
    entry = broker.api.orders["entry"]
    _settle(broker)  # entry filled, legs live
    _fill(entry["legs"][0], qty, price, 30)
    entry["legs"][1]["status"] = "canceled"
    broker.db.execute("UPDATE trades SET closed = ?", (USAGE_OUT_CLOSED,))
    broker.db.commit()


def _exit_after_backfill(broker, entry_side, qty, price):
    """The entry was settled before migration 0006 (filled, no order_fills row)."""
    broker.db.execute("UPDATE orders_log SET status = 'filled' WHERE client_order_id = 'entry'")
    broker.db.execute("DELETE FROM order_fills WHERE client_order_id = 'entry'")
    broker.db.commit()
    assert refresh_order_statuses(broker, broker.book_id()) == 1  # backfilled once...
    assert refresh_order_statuses(broker, broker.book_id()) == 0  # ...then never again
    _exit_order(broker, entry_side, qty, price)


def _exit_after_failed_resend(broker, entry_side, qty, price):
    """The entry first failed (unfilled, closed), then was resent under its id and filled."""
    db = broker.db
    db.execute("UPDATE orders_log SET status = 'failed' WHERE client_order_id = 'entry'")
    db.execute("DELETE FROM order_fills WHERE client_order_id = 'entry'")
    db.commit()
    _settle(broker)
    assert _trade(broker)["unfilled"] == 1
    db.execute("UPDATE orders_log SET status = 'pending' WHERE client_order_id = 'entry'")
    db.commit()
    _exit_order(broker, entry_side, qty, price)


BRACKETS = (_bracket_leg_past_older_lot, _bracket_leg_then_usage_out)
CLOSED_AT = "2026-12-08T15:30:00Z"
# (close path, entry side, instrument, qty, entry price, exit price, P&L cents, closed time)
CLOSE_PATHS = [
    (_exit_order, "buy", "stock", "10", "10", "12", 2000, CLOSED_AT),
    (_exit_order, "sell", "stock", "10", "10", "12.5", -2500, CLOSED_AT),  # a short loses
    (_exit_order, "buy", "option", "1", "2.00", "2.5", 5000, CLOSED_AT),  # x100 per contract
    (_bracket_leg_past_older_lot, "buy", "stock", "10", "10", "11", 1000, CLOSED_AT),
    (_bracket_leg_then_usage_out, "buy", "stock", "10", "10", "9", -1000, USAGE_OUT_CLOSED),
    (_exit_after_backfill, "buy", "stock", "10", "10", "12", 2000, CLOSED_AT),
    (_exit_after_failed_resend, "buy", "stock", "10", "10", "12", 2000, CLOSED_AT),
    # -4.995: half a cent rounds away from zero
    (_usage_out, "buy", "stock", "10", "10", "9.5005", -500, USAGE_OUT_CLOSED),
]


@pytest.mark.parametrize(
    ("close", "side", "instrument", "qty", "entry_price", "price", "pnl", "closed"), CLOSE_PATHS
)
def test_each_close_path_closes_with_fill_pnl(
    make_broker, close, side, instrument, qty, entry_price, price, pnl, closed
):
    broker = make_broker("aggressive")
    entry = _send(broker, "entry", side, qty, bracket=close in BRACKETS, instrument=instrument)
    _fill(entry, qty, entry_price, 5)
    close(broker, side, qty, price)
    _settle(broker)
    assert tuple(_trade(broker)) == (closed, price, pnl, 0)


def test_partial_close_accumulates_and_resettling_changes_nothing(make_broker):
    broker = make_broker("aggressive")
    _fill(_send(broker, "entry", "buy", "10"), "10", "10", 0)
    _fill(_send(broker, "close-1", "sell", "4", is_opening=False), "4", "12", 10)
    _settle(broker)
    _settle(broker)  # same fills again (or after a restart): no double count
    assert tuple(_trade(broker)) == (None, "12", 800, 0)  # open, P&L realized so far

    _fill(_send(broker, "close-2", "sell", "6", is_opening=False), "6", "9", 20)
    _settle(broker)
    _settle(broker)
    assert tuple(_trade(broker)) == ("2026-12-08T15:20:00Z", "10.2", 200, 0)


@pytest.mark.parametrize("status", ["canceled", "expired", "rejected"])
def test_unfilled_entry_is_closed_and_left_out_of_stats(make_broker, status):
    broker = make_broker("aggressive")
    _fill(_send(broker, "entry", "buy", "10"), "0", None, 5, status=status)
    _settle(broker)
    assert tuple(_trade(broker)) == ("2026-12-08T15:05:00Z", None, None, 1)
    assert source_stats(broker.db) == []


@pytest.mark.parametrize("is_leg_lost", [False, True])
def test_bracket_closes_without_nested_legs_and_reads_stop(make_broker, is_leg_lost):
    broker = make_broker("aggressive")
    broker.api.has_legs_on_read = False  # reads by client id answer legs: None
    entry = _send(broker, "entry", "buy", "10", bracket=True)
    _fill(entry, "10", "10", 5)
    _settle(broker)
    assert broker.api.reads == 3  # the entry, then each live leg by its id
    if is_leg_lost:
        _fill(entry["legs"][0], "4", "11", 20, status="partially_filled")
        _settle(broker)  # the partial fill is stored...
        entry["legs"] = []  # ...then Alpaca answers 404 for both legs: stored as failed
    else:
        _fill(entry["legs"][0], "10", "11", 30)
        entry["legs"][1]["status"] = "canceled"
    _settle(broker)
    reads = broker.api.reads
    _settle(broker)
    assert broker.api.reads == reads == (9 if is_leg_lost else 6)  # legs settled: no re-read
    # A lost leg keeps its partial exit: 4 at $11, still open with $4 realized.
    closed = (None, "11", 400, 0) if is_leg_lost else (CLOSED_AT, "11", 1000, 0)
    assert tuple(_trade(broker)) == closed

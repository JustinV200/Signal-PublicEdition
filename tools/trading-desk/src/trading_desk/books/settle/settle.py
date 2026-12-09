"""settle_trades: close a book's trades and score realized P&L from Alpaca's fills.

Every close path ends in Alpaca fills the desk stores in order_fills (migration 0006,
written by broker.record_answer): code stop/target exits, decider closes and usage-out
closes are orders_log rows without a trades row; a bracket's exit legs sit under their
entry's client_order_id. This replays all of a book's fills (books.settle.lots) and rewrites
each trade's entry/exit price, pnl_cents, unfilled flag and closed time. Derived only from
stored rows, so re-running it over the same fills changes nothing and a restarted daemon
gets the same answer.

Rules:
- Closed when its lot is fully exited and its entry order (and any bracket legs) is final,
  at the last exit fill's time. A partial close keeps the trade open with the P&L realized
  so far in pnl_cents (the ledger and stats count pnl_cents of closed trades only).
- An entry that ended canceled, expired, rejected or failed with nothing filled is marked
  unfilled = 1 and closed with no P&L; stats leaves it out. If a failed entry is later
  resent under the same id and fills, it is reopened.
- `closed` is set once and never moved or cleared, except for a trade this module marked
  unfilled that has since filled. A trade closed elsewhere (usage-out marks it done)
  keeps its closed time; its P&L still comes from the fills. Run it after
  refresh_order_statuses, whose backfill reads orders settled before migration 0006, so
  older lots are in place before any later exit is matched.
- P&L is (exit - entry) x qty (x 100 for options), signed for shorts, from fill prices.
  TODO: fees aren't subtracted (Alpaca's order JSON carries none; stocks are
  commission-free, options' regulatory fees and crypto's in-kind fee are missed).
"""

import sqlite3
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation

from trading_desk.books.cents import to_cents
from trading_desk.books.settle.lots import ZERO, Fill, Lot, replay
from trading_desk.broker import FAILED, FINAL_ORDER_STATUSES, MISSING_PREFIX

OPTION_INSTRUMENTS = ("option", "us_option")
OPTION_MULTIPLIER = Decimal(100)
DEAD_ENTRY_STATUSES = ("canceled", "expired", "rejected", FAILED)
FINAL_STATUSES = (*FINAL_ORDER_STATUSES, FAILED)
TRADES_SQL = (
    "SELECT t.id, t.symbol, t.instrument, t.side, t.qty, t.client_order_id, t.adopted, "
    "t.entry, t.opened, o.status AS entry_status FROM trades t LEFT JOIN orders_log o "
    "ON o.client_order_id = t.client_order_id WHERE t.book_id = ? ORDER BY t.id"
)
# Placeholder rows for orders Alpaca no longer knows carry no fill and are left out, so
# one can never stand in for a real entry fill; rowid order puts the first-stored first.
FILLS_SQL = (
    "SELECT f.client_order_id, f.is_leg, f.status, f.filled_qty, f.filled_avg_price, "
    "f.event_at, o.symbol FROM order_fills f JOIN orders_log o "
    "ON o.client_order_id = f.client_order_id WHERE o.book_id = ? AND o.adopted = 0 "
    "AND f.alpaca_order_id NOT LIKE ? ORDER BY f.rowid"
)
# Rewritten every run. closed: set once (never moved), except for a trade this module had
# marked unfilled that has since filled: its unfilled close time is replaced (by the exit
# time if it is already flat, else cleared).
UPDATE_SQL = (
    "UPDATE trades SET entry = COALESCE(:entry, entry), exit = :exit, pnl_cents = :pnl, "
    "closed = CASE WHEN unfilled = 1 AND :unfilled = 0 THEN :closed "
    "WHEN :closed IS NOT NULL THEN COALESCE(closed, :closed) ELSE closed END, "
    "unfilled = :unfilled WHERE id = :id"
)
# Stored average exit price: 6 places is finer than any Alpaca price tick.
EXIT_PRICE_STEP = Decimal("0.000001")


def settle_trades(db: sqlite3.Connection, book_id: int, now: datetime) -> None:
    """Rewrite every trade of the book from its stored fills. Idempotent.

    Call after broker.refresh_order_statuses and before build_ledger, so the ledger's
    realized P&L includes trades closed since the last read.

    Args:
        db: desk.db.
        book_id: The books row.
        now: Close time for an unfilled entry that has no Alpaca timestamp.
    """
    # shortcut: replays the book's whole history each call; fine for hundreds of trades,
    # replay only symbols with open trades if it grows to many thousands.
    trades = db.execute(TRADES_SQL, (book_id,)).fetchall()
    fills_by_cid: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for row in db.execute(FILLS_SQL, (book_id, MISSING_PREFIX + "%")):
        fills_by_cid[row["client_order_id"]].append(row)
    trade_ids = {t["client_order_id"]: t["id"] for t in trades}
    lots = {t["id"]: _entry_lot(t, fills_by_cid[t["client_order_id"]]) for t in trades}
    entries = [fill for fill, _ in lots.values() if fill is not None]
    replay(entries + _exit_fills(fills_by_cid, trade_ids))
    with db:
        db.executemany(
            UPDATE_SQL,
            [_update(t, lots[t["id"]][1], fills_by_cid[t["client_order_id"]], now) for t in trades],
        )


def _entry_lot(trade: sqlite3.Row, fills: list[sqlite3.Row]) -> tuple[Fill | None, Lot | None]:
    """The trade's entry fill and lot (None, None before anything filled). An adopted
    trade's lot is the position reconcile found, at its adoption time."""
    if trade["adopted"]:
        lot = _lot(trade, Decimal(trade["qty"]), _decimal(trade["entry"]))
        return Fill(trade["opened"] or "", trade["symbol"], lot.qty, entry=lot), lot
    parent = next((f for f in fills if not f["is_leg"]), None)
    if parent is None or Decimal(parent["filled_qty"]) <= ZERO:
        return None, None
    lot = _lot(trade, Decimal(parent["filled_qty"]), _decimal(parent["filled_avg_price"]))
    return Fill(parent["event_at"], trade["symbol"], lot.qty, entry=lot), lot


def _lot(trade: sqlite3.Row, qty: Decimal, price: Decimal | None) -> Lot:
    """A lot for the trade: long when its opening side was buy, short when sell."""
    direction = 1 if trade["side"] == "buy" else -1
    multiplier = OPTION_MULTIPLIER if trade["instrument"] in OPTION_INSTRUMENTS else Decimal(1)
    return Lot(trade["id"], direction, multiplier, price, qty)


def _exit_fills(
    fills_by_cid: dict[str, list[sqlite3.Row]], trade_ids: dict[str, int]
) -> list[Fill]:
    """Every filled order that isn't a trade's entry: closes (no trades row) and bracket
    legs (booked to their own trade first)."""
    exits = []
    for cid, rows in fills_by_cid.items():
        for row in rows:
            is_entry = cid in trade_ids and not row["is_leg"]
            qty = Decimal(row["filled_qty"])
            if is_entry or qty <= ZERO:
                continue
            own = trade_ids.get(cid) if row["is_leg"] else None
            price = _decimal(row["filled_avg_price"])
            exits.append(Fill(row["event_at"], row["symbol"], qty, price, own_trade_id=own))
    return exits


def _update(
    trade: sqlite3.Row, lot: Lot | None, fills: list[sqlite3.Row], now: datetime
) -> dict[str, object]:
    """The UPDATE_SQL parameters for one trade after the replay (lot None: nothing filled)."""
    is_unfilled = (
        not trade["adopted"] and lot is None and trade["entry_status"] in DEAD_ENTRY_STATUSES
    )
    closed = None
    if lot is not None and lot.left <= ZERO and _is_final(trade, fills):
        closed = lot.last_exit_at
    elif is_unfilled:
        closed = next((f["event_at"] for f in fills if not f["is_leg"]), now.isoformat())
    has_exit = lot is not None and lot.exited > ZERO
    has_price = lot is not None and lot.price is not None
    return {
        "id": trade["id"],
        # Adopted rows keep the entry reconcile wrote; desk entries get the fill price.
        "entry": format(lot.price, "f") if has_price and not trade["adopted"] else None,
        "exit": _average(lot.exit_value, lot.exited) if has_exit else None,
        "pnl": to_cents(lot.realized) if has_exit and has_price else None,
        "closed": closed,
        "unfilled": int(is_unfilled),
    }


def _is_final(trade: sqlite3.Row, fills: list[sqlite3.Row]) -> bool:
    """True when the trade's entry order and every bracket leg can't fill any more (an
    adopted trade has no desk orders, so it is)."""
    if trade["adopted"]:
        return True
    statuses = [trade["entry_status"], *(f["status"] for f in fills)]
    return all(status in FINAL_STATUSES for status in statuses)


def _average(total: Decimal, qty: Decimal) -> str:
    """total / qty to EXIT_PRICE_STEP, as TEXT without trailing zeros (12, not 12.000000)."""
    return format((total / qty).quantize(EXIT_PRICE_STEP).normalize(), "f")


def _decimal(text: str | None) -> Decimal | None:
    """A TEXT decimal column, None when empty, missing or not a finite number (reconcile
    can store "None" as an adopted row's entry)."""
    try:
        number = Decimal(text) if text else None
    except InvalidOperation:
        return None
    return number if number is not None and number.is_finite() else None

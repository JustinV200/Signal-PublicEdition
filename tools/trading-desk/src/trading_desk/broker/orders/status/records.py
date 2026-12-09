"""Desk DB rows for orders: written before an order is sent, updated with Alpaca's answer.

Every order gets a row in orders_log (the orders-per-hour cap, dedupe, resuming a retried
proposal, and the est_cost of pending entries); an opening order
also gets its trades row, whose client_order_id is fixed before sending so a retry after a
crash reuses it (spec section 14). A close has no trades row of its own: every answer's
fill figures go to order_fills, and books.settle_trades turns them into the trades'
closure, exit and P&L.
"""

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from trading_desk.broker.orders.status.fills import store_fills

PREFIX = "td-"
# Alpaca allows up to 128 characters; a 40-hex digest keeps ids short and collision-safe.
DIGEST_CHARS = 40
PENDING = "pending"
FAILED = "failed"
# Alpaca statuses after which an order never fills or changes again. Everything else
# counts as live: new, accepted, pending_new, partially_filled, held (a bracket leg
# waiting on its parent), pending_cancel, pending_replace, done_for_day (a gtc order
# resumes next session), calculated, stopped, suspended, accepted_for_bidding. replaced
# is final for that order id; the desk never replaces orders, so no successor exists.
FINAL_ORDER_STATUSES = ("filled", "canceled", "expired", "rejected", "replaced")
# Rows in one of these never change again; failed is the desk's own (Alpaca never had it).
SETTLED_STATUSES = (*FINAL_ORDER_STATUSES, FAILED)
# orders_log.qty is TEXT NOT NULL; a notional order stores its dollar size with this mark.
NOTIONAL_MARK = "$"
# trades.source until the caller sets one (migration 0005's default).
UNKNOWN_SOURCE = "unknown"


def client_order_id(book: str, proposal_id: str, role: str) -> str:
    """The fixed client_order_id for one leg of one proposal: same inputs, same id."""
    raw = "\x1f".join((book, proposal_id, role)).encode("utf-8")
    return PREFIX + hashlib.sha256(raw).hexdigest()[:DIGEST_CHARS]


def now_utc() -> str:
    """The current time as ISO-8601 UTC text (the DB's time format)."""
    return datetime.now(UTC).isoformat()


def size_text(qty: Decimal | None, notional: Decimal | None) -> str:
    """The order size for a TEXT column: the qty, or "$" + the notional."""
    if qty is not None:
        return format(qty, "f")
    return NOTIONAL_MARK + format(notional, "f")


def record_pending(db: sqlite3.Connection, row: dict[str, Any], is_opening: bool) -> None:
    """Write the leg's rows before sending. A leg that failed before is sent again under
    the same id, so its orders_log row is reset to pending with the new size and cost.

    Args:
        db: desk.db.
        row: book_id, client_order_id, symbol, instrument, side ("buy"/"sell"), qty and
            est_cost (decimal text); optional source (trades.source, default "unknown").
        is_opening: Also write the trades row.
    """
    with db:
        db.execute(
            "INSERT INTO orders_log (book_id, client_order_id, symbol, side, qty, est_cost, "
            "submitted_at, status) VALUES (:book_id, :client_order_id, :symbol, :side, :qty, "
            ":est_cost, :submitted_at, :status) ON CONFLICT (client_order_id) DO UPDATE SET "
            "qty = excluded.qty, est_cost = excluded.est_cost, "
            "submitted_at = excluded.submitted_at, status = excluded.status",
            row | {"submitted_at": now_utc(), "status": PENDING},
        )
        if is_opening:
            # source goes in with the row: a core trade must never be seen untagged, even
            # if the daemon dies between this write and the send (agent_trades.py).
            db.execute(
                "INSERT OR IGNORE INTO trades (book_id, symbol, instrument, side, qty, "
                "client_order_id, source) VALUES (:book_id, :symbol, :instrument, :side, :qty, "
                ":client_order_id, :source)",
                {"source": UNKNOWN_SOURCE} | row,
            )


def record_answer(db: sqlite3.Connection, client_order_id: str, order: dict[str, Any]) -> None:
    """Store Alpaca's order status and ids (bracket legs included) against the leg's rows,
    and the order's and legs' fill figures in order_fills (all in one transaction; a
    malformed fill row is skipped with a warning, never blocking the status write)."""
    ids = [order.get("id")] + [leg.get("id") for leg in order.get("legs") or []]
    with db:
        db.execute(
            "UPDATE orders_log SET status = ? WHERE client_order_id = ?",
            (str(order.get("status", "")), client_order_id),
        )
        db.execute(
            "UPDATE trades SET alpaca_order_ids = ? WHERE client_order_id = ?",
            (json.dumps([i for i in ids if i]), client_order_id),
        )
        store_fills(db, client_order_id, order, now_utc())


def recorded_legs(db: sqlite3.Connection, client_order_ids: list[str]) -> list[sqlite3.Row]:
    """The orders_log rows (client_order_id, status) of these ids that didn't fail, in the
    order given: legs a retried proposal must resume instead of being split again."""
    marks = ", ".join("?" * len(client_order_ids))
    rows = db.execute(
        "SELECT client_order_id, status FROM orders_log "
        f"WHERE status != ? AND client_order_id IN ({marks})",
        (FAILED, *client_order_ids),
    ).fetchall()
    found = {row["client_order_id"]: row for row in rows}
    return [found[cid] for cid in client_order_ids if cid in found]


def record_failure(db: sqlite3.Connection, client_order_id: str) -> None:
    """Mark a leg Alpaca refused; the same proposal retried reuses the id."""
    with db:
        db.execute(
            "UPDATE orders_log SET status = ? WHERE client_order_id = ?",
            (FAILED, client_order_id),
        )

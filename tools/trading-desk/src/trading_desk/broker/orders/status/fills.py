"""store_fills: keep Alpaca's fill figures for an order and its bracket legs in order_fills.

record_answer calls it with every answer Alpaca gives (submit, resume, status refresh), so
order_fills always holds the latest filled_qty / filled_avg_price per Alpaca order id.
Bracket child legs have no orders_log row; they are stored under the parent's
client_order_id with is_leg = 1. books.settle_trades replays these rows into the trades'
closure and realized P&L (migration 0006).
"""

import logging
import sqlite3
from decimal import Decimal
from typing import Any

from trading_desk.broker.fields import optional_decimal
from trading_desk.broker.transport.errors import BrokerError

logger = logging.getLogger(__name__)

# An answer without any Alpaca timestamp keeps the row's first time (fallback on insert),
# so a re-read never moves an old fill to "now".
UPSERT_SQL = (
    "INSERT INTO order_fills (alpaca_order_id, client_order_id, is_leg, status, filled_qty, "
    "filled_avg_price, event_at) VALUES (:id, :cid, :is_leg, :status, :qty, :price, "
    "COALESCE(:at, :fallback_at)) ON CONFLICT (alpaca_order_id) DO UPDATE SET "
    "status = excluded.status, filled_qty = excluded.filled_qty, "
    "filled_avg_price = excluded.filled_avg_price, "
    "event_at = COALESCE(:at, order_fills.event_at)"
)
# alpaca_order_id prefix of store_missing_fill's placeholder rows (no Alpaca id exists).
MISSING_PREFIX = "missing:"
# Alpaca's timestamps in the order they best place the order's fill in time.
TIME_FIELDS = ("filled_at", "updated_at", "submitted_at", "created_at")


def store_fills(
    db: sqlite3.Connection, client_order_id: str, order: dict[str, Any], fallback_at: str
) -> None:
    """Upsert the order's and its legs' fill rows. Call inside the caller's transaction.

    Args:
        db: desk.db.
        client_order_id: The desk's orders_log id the order was sent under.
        order: Alpaca's order JSON (legs nested under "legs").
        fallback_at: ISO time for a new row when Alpaca sent no timestamp.

    An order or leg whose fill figures aren't numbers is skipped with a warning (its
    status write must still land). With no fill row, that order is read back again on
    every refresh (backfill) until Alpaca sends usable figures.
    """
    orders = [(order, 0)] + [(leg, 1) for leg in order.get("legs") or []]
    for each, is_leg in orders:
        order_id = each.get("id")
        if not order_id:
            continue  # nothing to key it by; Alpaca always sends one in practice
        try:
            price = optional_decimal(each, "filled_avg_price")
            qty = optional_decimal(each, "filled_qty") or Decimal(0)
        except BrokerError as error:
            logger.warning("order %s: fill figures skipped: %s", order_id, error)
            continue
        row = {
            "id": str(order_id),
            "cid": client_order_id,
            "is_leg": is_leg,
            "status": str(each.get("status", "")),
            "qty": format(qty, "f"),
            "price": None if price is None else format(price, "f"),
            "at": _event_at(each),
            "fallback_at": fallback_at,
        }
        db.execute(UPSERT_SQL, row)


def store_missing_fill(db: sqlite3.Connection, client_order_id: str, status: str, at: str) -> None:
    """An empty fill row (nothing filled) for an order Alpaca no longer knows, keyed
    "missing:<client_order_id>", so the backfill doesn't read it again. Call inside the
    caller's transaction."""
    row = {
        "id": f"{MISSING_PREFIX}{client_order_id}",
        "cid": client_order_id,
        "is_leg": 0,
        "status": status,
        "qty": "0",
        "price": None,
        "at": None,
        "fallback_at": at,
    }
    db.execute(UPSERT_SQL, row)


def _event_at(order: dict[str, Any]) -> str | None:
    """The best timestamp Alpaca gave for when the order filled (or last changed)."""
    return next((str(order[name]) for name in TIME_FIELDS if order.get(name)), None)

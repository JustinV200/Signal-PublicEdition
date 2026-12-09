"""with_leg_reads: fill in a bracket's exit legs when Alpaca's read-back leaves them out.

GET /v2/orders:by_client_order_id may answer with legs null (Alpaca nests legs only when
asked; unverified, broker README). The legs' Alpaca ids are known from the submit answer
(order_fills rows with is_leg = 1; for a bracket sent before migration 0006, the ids in
trades.alpaca_order_ids), so each leg still live is read by id instead. A leg
already final is passed through from its stored row (no call); one Alpaca doesn't know
(404) is marked failed, keeping any fill already stored, so it counts as settled and
is never read again.
"""

import json
import sqlite3
from typing import Any

from trading_desk.broker.orders.status.records import FAILED, SETTLED_STATUSES
from trading_desk.broker.session import BookBroker
from trading_desk.broker.transport.errors import BrokerApiError

NOT_FOUND = 404
LEG_ROWS_SQL = (
    "SELECT alpaca_order_id, status, filled_qty, filled_avg_price, event_at FROM order_fills "
    "WHERE client_order_id = ? AND is_leg = 1 ORDER BY rowid"
)


def with_leg_reads(broker: BookBroker, cid: str, order: dict[str, Any]) -> dict[str, Any]:
    """order as Alpaca answered, or with "legs" rebuilt from per-leg reads when the answer
    has none and the order is known to have legs.

    Raises:
        BrokerApiError, BrokerError: A leg read failed (other than 404).
    """
    if order.get("legs"):
        return order
    rows = broker.db.execute(LEG_ROWS_SQL, (cid,)).fetchall()
    if rows:
        return order | {"legs": [_leg(broker, row) for row in rows]}
    leg_ids = _known_leg_ids(broker.db, cid, order.get("id"))
    if not leg_ids:
        return order
    empty = {"filled_qty": "0", "filled_avg_price": None, "event_at": None}
    return order | {"legs": [_read(broker, leg_id, empty) for leg_id in leg_ids]}


def _leg(broker: BookBroker, row: sqlite3.Row) -> dict[str, Any]:
    """One leg's JSON: the stored row if it is settled, else Alpaca's by id."""
    if row["status"] in SETTLED_STATUSES:
        return _stored(row)
    return _read(broker, row["alpaca_order_id"], row)


def _read(broker: BookBroker, order_id: str, stored: Any) -> dict[str, Any]:
    """Alpaca's leg by id; on 404 the stored fill (a partial fill before it vanished, or
    nothing) marked failed. stored: a leg row, or a mapping of the same fill columns."""
    try:
        return broker.call(lambda: broker.api.get_order(order_id))
    except BrokerApiError as error:
        if error.status != NOT_FOUND:
            raise
    return {
        "id": order_id,
        "status": FAILED,
        "filled_qty": stored["filled_qty"],
        "filled_avg_price": stored["filled_avg_price"],
        "filled_at": stored["event_at"],
    }


def _known_leg_ids(db: sqlite3.Connection, cid: str, parent_id: Any) -> list[str]:
    """Leg ids an earlier answer stored in the trade's alpaca_order_ids (all but the
    parent's); empty for a close order or a simple entry."""
    row = db.execute("SELECT alpaca_order_ids FROM trades WHERE client_order_id = ?", (cid,))
    found = row.fetchone()
    ids = json.loads(found[0]) if found else []
    return [str(i) for i in ids if i and str(i) != str(parent_id)]


def _stored(row: sqlite3.Row) -> dict[str, Any]:
    """A stored leg row back as Alpaca-shaped JSON (re-stored unchanged)."""
    return {
        "id": row["alpaca_order_id"],
        "status": row["status"],
        "filled_qty": row["filled_qty"],
        "filled_avg_price": row["filled_avg_price"],
        "filled_at": row["event_at"],
    }

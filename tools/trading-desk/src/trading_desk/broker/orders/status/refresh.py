"""Read orders back from Alpaca by client_order_id into orders_log.

place() stores only the status Alpaca answered at submit (accepted, new, pending_new);
read_back is the one way a recorded leg's status is brought up to date, used by resume()
for a retried proposal and by refresh_order_statuses for every unsettled order of a book
(so a filled entry stops counting as pending cost on top of its position's cost basis,
and order_fills gets the fills books.settle_trades closes trades from).
"""

import logging
import sqlite3
from typing import Any

from trading_desk.broker.orders.status.fills import store_missing_fill
from trading_desk.broker.orders.status.leg_reads import with_leg_reads
from trading_desk.broker.orders.status.records import (
    FAILED,
    FINAL_ORDER_STATUSES,
    SETTLED_STATUSES,
    now_utc,
    record_answer,
    record_failure,
)
from trading_desk.broker.session import BookBroker
from trading_desk.broker.transport.errors import BrokerApiError

logger = logging.getLogger(__name__)
NOT_FOUND = 404
# Final statuses an order can end in with something filled.
BACKFILL_STATUSES = ("filled", "canceled", "expired")


def read_back(broker: BookBroker, cid: str) -> dict[str, Any]:
    """Fetch the order with this client_order_id and store its status, ids and fills (a
    bracket's legs read one by one when the answer leaves them out: leg_reads).

    Raises:
        BrokerApiError: Alpaca refused the read. On 404 (Alpaca never saw the order) the
            leg is marked failed first, so it stops reserving pot and a retry resends it;
            a row already final (a backfill read) keeps its status and gets an empty
            fill row instead, so it isn't read again.
        BrokerError: Any other read failure.
    """
    try:
        order = broker.call(lambda: broker.api.get_order_by_client_id(cid))
    except BrokerApiError as error:
        if error.status == NOT_FOUND:
            _record_not_found(broker.db, cid)
        raise
    order = with_leg_reads(broker, cid, order)
    record_answer(broker.db, cid, order)
    return order


def _record_not_found(db: sqlite3.Connection, cid: str) -> None:
    """A 404. A live row is marked failed. A row Alpaca had already settled keeps its
    status, and the read isn't repeated: with a fill row of its own (a re-read for its
    bracket legs) its live legs are marked failed; without one (a backfill) it gets an
    empty "missing:" fill row."""
    row = db.execute("SELECT status FROM orders_log WHERE client_order_id = ?", (cid,)).fetchone()
    if row is None or row[0] not in FINAL_ORDER_STATUSES:
        record_failure(db, cid)
        return
    logger.warning("order %s (%s) not found at Alpaca; its fills can't be read", cid, row[0])
    has_parent = db.execute(
        "SELECT 1 FROM order_fills WHERE client_order_id = ? AND is_leg = 0", (cid,)
    ).fetchone()
    with db:
        if has_parent:
            marks = ", ".join("?" * len(SETTLED_STATUSES))
            db.execute(
                "UPDATE order_fills SET status = ? WHERE client_order_id = ? AND is_leg = 1 "
                f"AND status NOT IN ({marks})",
                (FAILED, cid, *SETTLED_STATUSES),
            )
        else:
            store_missing_fill(db, cid, row[0], now_utc())


def refresh_order_statuses(broker: BookBroker, book_id: int) -> int:
    """read_back every desk-sent orders_log row of the book not yet settled (or whose
    bracket legs aren't). Call it before books.settle_trades and the book's ledger.

    Args:
        broker: The book's handle (its db is desk.db).
        book_id: The books row.

    Returns:
        How many rows were read.

    Raises:
        BrokerApiError, BrokerError: A read failed (other than 404, which marks the row
            failed). Rows already read keep their new status; the rest stay as they were
            (overcounting pending cost, the safe way).
    """
    cids = _unsettled(broker.db, book_id)
    for cid in cids:
        try:
            read_back(broker, cid)
        except BrokerApiError as error:
            if error.status != NOT_FOUND:
                raise
    return len(cids)


def _unsettled(db: sqlite3.Connection, book_id: int) -> list[str]:
    """client_order_ids of the book's desk-sent orders to read back:
    - not yet settled;
    - an entry while one of its bracket exit legs is still live, even once its trade is
      marked closed (usage-out can close it before a leg's fill is read), so the fill
      is seen. It ends when every leg is final, or failed (Alpaca no longer knows it);
      failed entries and unfilled trades are never re-read;
    - backfill: a final order that may carry fills (filled, canceled, expired) but has no
      order_fills row of its own, e.g. settled before migration 0006. Read once: the
      answer writes the row, so this stops by itself.
    Adopted rows are skipped: their status keeps reconcile's "adopted:" mark and they
    hold no cost."""
    settled_sql, settled = _in_list("s", SETTLED_STATUSES)
    backfill_sql, backfill = _in_list("b", BACKFILL_STATUSES)
    rows = db.execute(
        "SELECT o.client_order_id FROM orders_log o LEFT JOIN trades t "
        "ON t.client_order_id = o.client_order_id WHERE o.book_id = :book AND o.adopted = 0 "
        f"AND (o.status NOT IN ({settled_sql}) "
        f"OR (o.status IN ({backfill_sql}) AND NOT EXISTS (SELECT 1 FROM order_fills f "
        "WHERE f.client_order_id = o.client_order_id AND f.is_leg = 0)) "
        "OR (t.id IS NOT NULL AND t.unfilled = 0 AND o.status != :failed AND EXISTS "
        "(SELECT 1 FROM order_fills f WHERE f.client_order_id = o.client_order_id "
        f"AND f.status NOT IN ({settled_sql})))) ORDER BY o.id",
        {"book": book_id, "failed": FAILED, **settled, **backfill},
    ).fetchall()
    return [row[0] for row in rows]


def _in_list(prefix: str, values: tuple[str, ...]) -> tuple[str, dict[str, str]]:
    """An IN list of named parameters: (":s0, :s1", {"s0": ..., "s1": ...})."""
    params = {f"{prefix}{n}": value for n, value in enumerate(values)}
    return ", ".join(f":{name}" for name in params), params

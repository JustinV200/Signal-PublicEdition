"""settle_entry: cancel a usage-out trade's open orders and read how much it still holds.

Alpaca refuses a close while a bracket's child legs still hold the shares, and an entry
that hasn't filled must not fill after usage ran out (no new trades, spec 7.11). So
before a close, every open order of the trade (the entry, its bracket legs) is canceled.
Alpaca cancels asynchronously: an order sits in pending_cancel (and can still fill) until
the cancel lands, so the trade is only settled once a run cancels nothing and every one of
its orders is final. Until then the caller sends nothing: a cover bought while a short's
bracket buy legs are still pending_cancel could fill alongside them and leave the account
long. What a settled trade holds comes from Alpaca's own fills: the entry's filled_qty
less what its exit legs filled. A trade whose entry never filled therefore holds nothing,
and its close can't take another trade's (or an adopted position's) shares.
"""

import json
import sqlite3
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from trading_desk.broker import FINAL_ORDER_STATUSES, BookBroker, BrokerApiError, decimal_field

# Alpaca answers 404 for an order it never saw and 422 for one it can't cancel (assumed for
# pending_cancel; a canceled order answered 2xx on paper and filled ones weren't probed),
# so an order's status is read before cancelling one of unknown status.
NOT_FOUND = 404
NOT_CANCELABLE = 422


@dataclass(frozen=True)
class EntryState:
    """A usage-out trade's entry after its open orders were canceled.

    Attributes:
        held_qty: What the trade holds by Alpaca's fills (0 if it never filled). Only
            final once is_settled.
        is_settled: Nothing was canceled this run and every order of the trade is final,
            so held_qty can't change any more. False means wait for a later run.
    """

    held_qty: Decimal
    is_settled: bool


def settle_entry(broker: BookBroker, row: sqlite3.Row) -> EntryState:
    """Cancel the trade's open orders, then read what it holds.

    Args:
        broker: The book's handle.
        row: A journal.pending_sells row (client_order_id, alpaca_order_ids).

    Returns:
        The entry's state.

    Raises:
        BrokerError: An order couldn't be read or canceled (retry on the next run), or
            Alpaca's entry order has no usable filled_qty.
    """
    entry = _entry_order(broker, row["client_order_id"])
    statuses = _statuses(entry)
    db_only = [i for i in json.loads(row["alpaca_order_ids"]) if i not in statuses]
    live = [oid for oid, status in statuses.items() if status not in FINAL_ORDER_STATUSES]
    # A cancel taken now lands later; a 422 on a live order means it's pending_cancel.
    # A DELETE on an already-canceled order answers 2xx, so db_only ids are read first.
    to_cancel = live + [oid for oid in db_only if not _is_final(broker, oid)]
    canceled = [oid for oid in to_cancel if _cancel(broker, oid)]
    is_settled = not canceled and not live and not _any_open(broker, db_only)
    return EntryState(_held_qty(entry), is_settled)


def _entry_order(broker: BookBroker, cid: str) -> dict[str, Any] | None:
    """The trade's entry order at Alpaca, or None if Alpaca never saw it."""
    try:
        return broker.call(lambda: broker.api.get_order_by_client_id(cid))
    except BrokerApiError as error:
        if error.status == NOT_FOUND:
            return None
        raise


def _statuses(entry: dict[str, Any] | None) -> dict[str, Any]:
    """Status per order id of the entry and its bracket legs, parent first."""
    orders = [entry, *(entry.get("legs") or [])] if entry else []
    return {str(o.get("id")): o.get("status") for o in orders if o.get("id")}


def _is_final(broker: BookBroker, order_id: str) -> bool:
    """True if Alpaca says the order is final; an unknown one (404) counts as not final."""
    try:
        order = broker.call(lambda: broker.api.get_order(order_id))
    except BrokerApiError as error:
        if error.status == NOT_FOUND:
            return False
        raise
    return order.get("status") in FINAL_ORDER_STATUSES


def _any_open(broker: BookBroker, order_ids: list[str]) -> bool:
    """True if Alpaca's open orders (legs nested) include any of these ids. Only for ids
    the entry read didn't carry, whose status is otherwise unknown after a 422."""
    if not order_ids:
        return False
    orders = broker.call(broker.api.get_open_orders)
    open_ids = {str(o.get("id")) for p in orders for o in (p, *(p.get("legs") or []))}
    return not open_ids.isdisjoint(order_ids)


def _cancel(broker: BookBroker, order_id: str) -> bool:
    """Cancel one order: True if Alpaca took the cancel, False if it wasn't cancelable."""
    try:
        broker.call(lambda: broker.api.cancel_order(order_id))
    except BrokerApiError as error:
        if error.status in (NOT_FOUND, NOT_CANCELABLE):
            return False
        raise
    return True


def _held_qty(entry: dict[str, Any] | None) -> Decimal:
    """The entry's filled quantity less what its exit legs filled."""
    if entry is None:
        return Decimal(0)
    exited = sum((decimal_field(leg, "filled_qty") for leg in entry.get("legs") or []), Decimal(0))
    return decimal_field(entry, "filled_qty") - exited

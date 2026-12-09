"""reconcile: on startup, match Alpaca's positions and open orders to the desk DB (spec 14).

Positions match open trades by symbol (compared without the crypto "/", which Alpaca
writes in orders but may drop in positions); open orders match orders_log by client_order_id.
Anything Alpaca has that the desk doesn't is adopted: recorded with adopted = 1 and no
thesis, so it shows up as unplanned. Every position no broker-side stop protects comes
back as a Watch for the code-side stop/target watcher to re-arm. Positions in the book's
core symbols are left alone: the core rebalancer owns them.
"""

import sqlite3
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from trading_desk.broker.agent_trades import managed_core
from trading_desk.broker.fields import signed_qty, symbol_key
from trading_desk.broker.orders.status import NOTIONAL_MARK, client_order_id, now_utc
from trading_desk.broker.session import BookBroker
from trading_desk.broker.transport.errors import BrokerError

# Order types that hold a position's stop at Alpaca (a bracket's stop leg is one of these).
STOP_TYPES = ("stop", "stop_limit", "trailing_stop")
ADOPTED_STATUS_PREFIX = "adopted:"


@dataclass(frozen=True)
class Watch:
    """A position the code must watch (no broker-side stop).

    Attributes:
        symbol: The position's symbol.
        qty: Signed quantity (negative for a short).
        trade_id: Its trades row.
        stop, target: From its thesis; None for an adopted position (decider must set them).
        is_adopted: The desk didn't open it.
    """

    symbol: str
    qty: Decimal
    trade_id: int
    stop: Decimal | None
    target: Decimal | None
    is_adopted: bool


@dataclass(frozen=True)
class ReconcileReport:
    """What reconcile found.

    Attributes:
        watches: Positions to watch in code.
        adopted_positions: Symbols of positions recorded as adopted trades.
        adopted_orders: client_order_ids of open orders recorded as adopted.
        stale_trade_ids: Open trades with no position and no open order at Alpaca (closed
            or canceled while the desk was down); the journal settles them.
    """

    watches: tuple[Watch, ...]
    adopted_positions: tuple[str, ...]
    adopted_orders: tuple[str, ...]
    stale_trade_ids: tuple[int, ...]


def reconcile(broker: BookBroker) -> ReconcileReport:
    """Read positions and open orders, adopt orphans and list the positions to watch.

    Raises:
        BrokerApiError: A read failed after retries.
        BrokerError: The book has no desk.db row.
    """
    positions = broker.call(broker.api.get_positions)
    orders = broker.call(broker.api.get_open_orders)
    book_id = broker.book_id()
    adopted_orders = _adopt_orders(broker.db, book_id, orders)
    watches, adopted_positions = [], []
    core_keys = managed_core(broker.db, book_id, broker.book.core)
    for position in positions:
        if symbol_key(position["symbol"]) in core_keys:
            # A core holding is code's (rebalance package): never adopted, no exits. One
            # with an open agent trade isn't core yet, so that trade keeps its watch.
            continue
        trade = _open_trade(broker.db, book_id, position["symbol"])
        if trade is None:
            trade = _adopt_position(broker, book_id, position)
            adopted_positions.append(position["symbol"])
        if not _has_broker_stop(position["symbol"], orders):
            watches.append(_watch(position, trade))
    held = {symbol_key(p["symbol"]) for p in positions}
    open_ids = {o.get("client_order_id") for o in orders}
    stale = [
        row["id"]
        for row in _open_trades(broker.db, book_id)
        if symbol_key(row["symbol"]) not in held and row["client_order_id"] not in open_ids
    ]
    return ReconcileReport(tuple(watches), tuple(adopted_positions), adopted_orders, tuple(stale))


def _open_trades(db: sqlite3.Connection, book_id: int) -> list[sqlite3.Row]:
    """The book's open trades with their thesis stop/target (NULL when there's no thesis)."""
    return db.execute(
        "SELECT t.id, t.symbol, t.client_order_id, t.adopted, h.stop, h.target FROM trades t "
        "LEFT JOIN theses h ON h.trade_id = t.id WHERE t.book_id = ? AND t.closed IS NULL "
        "ORDER BY t.id",
        (book_id,),
    ).fetchall()


def _open_trade(db: sqlite3.Connection, book_id: int, symbol: str) -> sqlite3.Row | None:
    """The newest open trade in symbol, preferring one with a thesis."""
    key = symbol_key(symbol)
    rows = [row for row in _open_trades(db, book_id) if symbol_key(row["symbol"]) == key]
    with_thesis = [row for row in rows if row["stop"] is not None]
    return (with_thesis or rows or [None])[-1]


def _adopt_position(broker: BookBroker, book_id: int, position: dict[str, Any]) -> sqlite3.Row:
    """Record an unknown position as an adopted trade with no thesis."""
    qty = signed_qty(position)
    # Never sent, so the id only needs to be unique: the time makes a re-adoption distinct.
    cid = client_order_id(broker.book.name, f"adopt:{position['symbol']}:{now_utc()}", "open")
    with broker.db:
        broker.db.execute(
            "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id, "
            "opened, entry, adopted) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)",
            (
                book_id,
                position["symbol"],
                str(position.get("asset_class", "")),
                "buy" if qty > 0 else "sell",
                format(abs(qty), "f"),
                cid,
                now_utc(),
                str(position.get("avg_entry_price", "")),
            ),
        )
    return _open_trade(broker.db, book_id, position["symbol"])  # type: ignore[return-value]


def _adopt_orders(
    db: sqlite3.Connection, book_id: int, orders: list[dict[str, Any]]
) -> tuple[str, ...]:
    """Record open orders orders_log doesn't know, as Alpaca sent them; returns their ids.

    Raises:
        BrokerError: An unknown order without a valid side or size (can't be recorded).
    """
    known = {row[0] for row in db.execute("SELECT client_order_id FROM orders_log")}
    adopted = [order for order in orders if order.get("client_order_id") not in known]
    with db:
        for order in adopted:
            db.execute(
                "INSERT INTO orders_log (book_id, client_order_id, symbol, side, qty, "
                "submitted_at, status, adopted) VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
                (
                    book_id,
                    order["client_order_id"],
                    order.get("symbol", ""),
                    _side(order),
                    _size(order),
                    str(order.get("submitted_at") or now_utc()),
                    ADOPTED_STATUS_PREFIX + str(order.get("status", "")),
                ),
            )
    return tuple(order["client_order_id"] for order in adopted)


def _side(order: dict[str, Any]) -> str:
    """The order's side as Alpaca sent it; refuses to guess."""
    side = order.get("side")
    if side not in ("buy", "sell"):
        raise BrokerError(f"open order {order.get('client_order_id')} has no valid side: {side!r}")
    return side


def _size(order: dict[str, Any]) -> str:
    """The order's qty, or "$" + its notional, as Alpaca sent it."""
    if order.get("qty") is not None:
        return str(order["qty"])
    if order.get("notional") is not None:
        return NOTIONAL_MARK + str(order["notional"])
    raise BrokerError(f"open order {order.get('client_order_id')} has no qty or notional")


def _has_broker_stop(symbol: str, orders: list[dict[str, Any]]) -> bool:
    """True when an open order (or a nested bracket leg) is a stop on symbol."""
    flat = orders + [leg for order in orders for leg in order.get("legs") or []]
    key = symbol_key(symbol)
    return any(symbol_key(o.get("symbol", "")) == key and o.get("type") in STOP_TYPES for o in flat)


def _watch(position: dict[str, Any], trade: sqlite3.Row) -> Watch:
    """A Watch from a position and its trade row (thesis prices as exact Decimals)."""
    stop, target = trade["stop"], trade["target"]
    return Watch(
        symbol=position["symbol"],
        qty=signed_qty(position),
        trade_id=trade["id"],
        stop=Decimal(stop) if stop is not None else None,
        target=Decimal(target) if target is not None else None,
        is_adopted=bool(trade["adopted"]),
    )

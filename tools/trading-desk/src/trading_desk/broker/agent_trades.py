"""Which symbols are the core's: from the book's config and its open trades in desk.db.

trades.source "core" marks the core rebalancer's trades (written with the row, before the
send). A symbol is code-managed core (managed_core) when it's in the book's configured
core or still held under an open core trade (removed from the config, not sold yet),
unless an agent (or adopted) trade is open in it: that one isn't core until the trade
closes, so the rebalancer leaves it, reconcile watches the trade, the agent may close it
and the pack lists it. Everything that tells the two apart reads it from here.
"""

import sqlite3
from collections.abc import Iterable

from trading_desk.broker.fields import symbol_key

# trades.source of an order the core rebalancer opened.
CORE_SOURCE = "core"


def agent_trade_symbols(db: sqlite3.Connection, book_id: int) -> frozenset[str]:
    """symbol_keys of the book's open trades the core rebalancer didn't open."""
    rows = db.execute(
        "SELECT DISTINCT symbol FROM trades WHERE book_id = ? AND closed IS NULL AND source != ?",
        (book_id, CORE_SOURCE),
    ).fetchall()
    return frozenset(symbol_key(row[0]) for row in rows)


def core_trade_symbols(db: sqlite3.Connection, book_id: int) -> frozenset[str]:
    """The symbols (as stored) of the book's open core trades."""
    rows = db.execute(
        "SELECT DISTINCT symbol FROM trades WHERE book_id = ? AND closed IS NULL AND source = ?",
        (book_id, CORE_SOURCE),
    ).fetchall()
    return frozenset(row[0] for row in rows)


def managed_core(db: sqlite3.Connection, book_id: int, core: Iterable[str]) -> frozenset[str]:
    """symbol_keys code manages as core: the configured core symbols and those still held
    under an open core trade, less any with an open agent trade."""
    symbols = {symbol_key(s) for s in core} | {
        symbol_key(s) for s in core_trade_symbols(db, book_id)
    }
    return frozenset(symbols - agent_trade_symbols(db, book_id))

"""Desk DB rows for the thesis side of a trade: the theses row and its usage-out marks.

The broker writes trades/orders_log; this module adds what the decider said about the
trade (spec 9's theses table), the trade's code-set source tag (migration 0005) and the
usage-out executor's marks (migration 0003, spec 7.11). Each write commits before
returning, so a crash right after can't lose it.
"""

import sqlite3
from datetime import UTC, datetime

from trading_desk.agents.decider import SOURCE_UNKNOWN, USAGE_OUT_SELL, Thesis


def store_thesis(
    db: sqlite3.Connection, client_order_id: str, thesis: Thesis, source: str = SOURCE_UNKNOWN
) -> bool:
    """Write the thesis and source tag for the trade opened by `client_order_id`; a second
    write of the thesis is a no-op.

    Args:
        db: desk.db.
        client_order_id: The opening leg's id (the broker wrote its trades row).
        thesis: The decider's thesis.
        source: The code-set tag for what started the trade (trades.source).

    Returns:
        True if the trade exists (thesis now stored), False if there's no such trade.
    """
    row = db.execute("SELECT id FROM trades WHERE client_order_id = ?", (client_order_id,))
    found = row.fetchone()
    if found is None:
        return False
    with db:
        db.execute("UPDATE trades SET source = ? WHERE id = ?", (source, found[0]))
        db.execute(
            "INSERT OR IGNORE INTO theses (trade_id, expected_gain_pct, stop, target, "
            "probability, horizon, rationale, usage_out_action, priced_in) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                found[0],
                thesis.expected_gain_pct,
                format(thesis.stop, "f"),
                format(thesis.target, "f"),
                thesis.probability,
                thesis.horizon,
                thesis.rationale,
                thesis.usage_out,
                thesis.priced_in,
            ),
        )
    return True


def pending_sells(db: sqlite3.Connection, book_id: int) -> list[sqlite3.Row]:
    """The book's open trades whose usage-out action is sell and that aren't done, oldest
    first, whether or not their entry filled (an unfilled entry still has an order to
    cancel). Columns: id, symbol, instrument, side, client_order_id, alpaca_order_ids,
    stop, target, usage_out_attempt."""
    return db.execute(
        "SELECT t.id, t.symbol, t.instrument, t.side, t.client_order_id, t.alpaca_order_ids, "
        "h.stop, h.target, h.usage_out_attempt FROM trades t JOIN theses h ON h.trade_id = t.id "
        "WHERE t.book_id = ? AND t.closed IS NULL AND h.usage_out_action = ? "
        "AND h.usage_out_done_at IS NULL ORDER BY t.id",
        (book_id, USAGE_OUT_SELL),
    ).fetchall()


def next_attempt(db: sqlite3.Connection, trade_id: int) -> int:
    """Move the trade's usage-out close to a new attempt (its last order ended dead at
    Alpaca) and return the new attempt number."""
    with db:
        db.execute(
            "UPDATE theses SET usage_out_attempt = usage_out_attempt + 1 WHERE trade_id = ?",
            (trade_id,),
        )
    row = db.execute("SELECT usage_out_attempt FROM theses WHERE trade_id = ?", (trade_id,))
    return int(row.fetchone()[0])


def mark_done(db: sqlite3.Connection, trade_id: int) -> None:
    """Record that the trade's usage-out is finished (closed, or nothing left held): it's
    never looked at again, and the trade is marked closed (books.settle_trades fills in
    the exit and P&L once the close's fill is read; it keeps this closed time)."""
    now = _now()
    with db:
        db.execute("UPDATE theses SET usage_out_done_at = ? WHERE trade_id = ?", (now, trade_id))
        db.execute("UPDATE trades SET closed = ? WHERE id = ? AND closed IS NULL", (now, trade_id))


def _now() -> str:
    """ISO-8601 UTC, the DB's time format."""
    return datetime.now(UTC).isoformat()

"""source_stats: per book and per source tag, how the desk's trades did (`trading-desk stats`).

Reads trades.source (migration 0005, set by code from what started the trade) and the
closed/pnl_cents that settle_trades derives from Alpaca's fills. Entries that never
filled (trades.unfilled, migration 0006) aren't counted at all. A trade closed without a
recorded P&L (e.g. marked done by usage-out before its close fill is read) counts as
closed but not in the win rate or the P&L. Money stays integer cents, as stored.
"""

import sqlite3
from dataclasses import dataclass

STATS_SQL = """
SELECT b.name AS book, t.source AS source,
    SUM(t.closed IS NULL) AS open_count,
    SUM(t.closed IS NOT NULL) AS closed_count,
    SUM(t.closed IS NOT NULL AND t.pnl_cents IS NOT NULL) AS scored,
    SUM(t.closed IS NOT NULL AND t.pnl_cents > 0) AS wins,
    COALESCE(SUM(CASE WHEN t.closed IS NOT NULL THEN t.pnl_cents END), 0) AS pnl_cents
FROM trades t JOIN books b ON b.id = t.book_id
WHERE t.unfilled = 0
GROUP BY b.name, t.source
ORDER BY b.name, t.source
"""


@dataclass(frozen=True)
class SourceStats:
    """One book's trades with one source tag.

    Attributes:
        book, source: The group.
        open_count: Trades not closed yet (entries still pending included).
        closed_count: Closed trades.
        scored: Closed trades with a recorded P&L (the win-rate and P&L base).
        wins: Scored trades with P&L above 0.
        pnl_cents: Realized P&L of the scored trades, integer cents.
    """

    book: str
    source: str
    open_count: int
    closed_count: int
    scored: int
    wins: int
    pnl_cents: int

    @property
    def win_rate(self) -> float | None:
        """Wins over scored trades, 0-1; None with nothing scored."""
        return self.wins / self.scored if self.scored else None

    @property
    def avg_pnl_cents(self) -> int | None:
        """Mean P&L per scored trade, whole cents (rounded); None with nothing scored."""
        return round(self.pnl_cents / self.scored) if self.scored else None


def source_stats(db: sqlite3.Connection) -> list[SourceStats]:
    """Every (book, source) group with at least one trade, by book then source.

    Raises:
        sqlite3.Error: desk.db can't be read (or predates migration 0006).
    """
    rows = db.execute(STATS_SQL).fetchall()
    return [SourceStats(*row) for row in rows]

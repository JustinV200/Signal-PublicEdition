"""How long a book's active sleeve has sat mostly in cash (the premarket idle-cash nudge).

Derived from stored rows, no state of its own: each agent trade is a span of ET days it was
held and its cost (fill price x qty, x 100 for options). A past trading day counts as idle
when the spans held that day cost less than a floor (the daemon passes a share of today's
sleeve value). shortcut: cost basis against today's sleeve value, not that day's market
value; store a daily invested mark if the count needs to be exact. A partially closed
trade counts at its full original qty until it is fully closed.
"""

import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from trading_desk.books.days import MARKET_TZ
from trading_desk.books.ledger import DAY_OPEN
from trading_desk.books.settle.settle import OPTION_INSTRUMENTS, OPTION_MULTIPLIER

# How far back the idle count looks (calendar days); it also bounds the trades read.
IDLE_LOOKBACK_DAYS = 30
FIRST_MARK_SQL = "SELECT MIN(ts) FROM equity_marks WHERE book_id = ? AND kind = ?"


@dataclass(frozen=True)
class SleeveSpan:
    """One agent trade as held days: ET day opened, ET day closed (None = still open), cost."""

    opened: date
    closed: date | None
    cost: Decimal


def sleeve_span(
    opened: str, closed: str | None, qty: str, entry: str | None, instrument: str
) -> SleeveSpan | None:
    """A trades row's span. Times are stored ISO UTC text.

    Returns:
        The span, or None when the row has no usable entry price (not filled yet, or an
        adopted trade stored with "").
    """
    try:
        cost = abs(Decimal(qty)) * Decimal(entry or "")
    except InvalidOperation:
        return None
    if instrument in OPTION_INSTRUMENTS:
        cost *= OPTION_MULTIPLIER
    return SleeveSpan(_market_day(opened), None if closed is None else _market_day(closed), cost)


def first_mark_day(db: sqlite3.Connection, book_id: int) -> date | None:
    """The book's first day-open mark: the first ET day the desk read it (None: never)."""
    row = db.execute(FIRST_MARK_SQL, (book_id, DAY_OPEN)).fetchone()
    return None if row[0] is None else date.fromisoformat(row[0])


def idle_days(
    spans: Iterable[SleeveSpan],
    first_day: date | None,
    today: date,
    floor: Decimal,
    is_trading_day: Callable[[date], bool],
) -> int:
    """Consecutive trading days before today whose held agent trades cost under floor.

    Counts back from yesterday, skipping closed-market days, and stops at the first day
    held at or over floor, at first_day (days before the desk ran aren't idle) or at
    IDLE_LOOKBACK_DAYS. A span counts on every day from its open day to its close day.
    """
    if first_day is None:
        return 0
    spans = tuple(spans)
    start = max(first_day, today - timedelta(days=IDLE_LOOKBACK_DAYS))
    count, day = 0, today - timedelta(days=1)
    while day >= start:
        if is_trading_day(day):
            if _held_on(spans, day) >= floor:
                break
            count += 1
        day -= timedelta(days=1)
    return count


def _held_on(spans: tuple[SleeveSpan, ...], day: date) -> Decimal:
    """The cost of the spans held on day (open on or before it, closed on or after it)."""
    held = (s.cost for s in spans if s.opened <= day and (s.closed is None or s.closed >= day))
    return sum(held, Decimal(0))


def _market_day(text: str) -> date:
    """The ET day of a stored ISO UTC time."""
    return datetime.fromisoformat(text).astimezone(MARKET_TZ).date()

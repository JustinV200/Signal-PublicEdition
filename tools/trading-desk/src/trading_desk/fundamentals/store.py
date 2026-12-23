"""The earnings cache in desk.db (migration 0008): save and load events and surprises, and
mark which fetch slots ran on which day, so a restart neither refetches nor forgets.

Blocking: call on the desk.db worker thread.
"""

import sqlite3
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from trading_desk.fundamentals.fetch import FetchResult
from trading_desk.fundamentals.models import EarningsData, EarningsEvent, EpsSurprise

# Events older than this are dropped at load: only the latest report matters for the pack.
KEEP_EVENT_DAYS = 120

SAVE_EVENT_SQL = (
    "INSERT OR REPLACE INTO earnings_events (symbol, date, hour, eps_estimate, eps_actual, "
    "revenue_estimate, revenue_actual, fetched_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)
DELETE_RANGE_SQL = "DELETE FROM earnings_events WHERE symbol = ? AND date BETWEEN ? AND ?"
SAVE_SURPRISE_SQL = (
    "INSERT OR REPLACE INTO eps_surprises (symbol, period, actual, estimate, surprise_pct, "
    "fetched_at) VALUES (?, ?, ?, ?, ?, ?)"
)
LOAD_EVENTS_SQL = (
    "SELECT symbol, date, hour, eps_estimate, eps_actual, revenue_estimate, revenue_actual "
    "FROM earnings_events WHERE date >= ?"
)
LOAD_SURPRISES_SQL = "SELECT symbol, period, actual, estimate, surprise_pct FROM eps_surprises"
MARK_SQL = "INSERT OR REPLACE INTO earnings_fetches (day, slot, done_at) VALUES (?, ?, ?)"
SLOTS_SQL = "SELECT slot FROM earnings_fetches WHERE day = ?"


def save_events(
    db: sqlite3.Connection,
    symbol: str,
    window: tuple[date, date],
    events: Iterable[EarningsEvent],
) -> None:
    """Replace symbol's events in the fetched window (first..last day, inclusive), so a
    report Finnhub moved to another date doesn't linger at the old one."""
    now = datetime.now(UTC).isoformat()
    with db:
        db.execute(DELETE_RANGE_SQL, (symbol, window[0].isoformat(), window[1].isoformat()))
        db.executemany(SAVE_EVENT_SQL, [_event_row(event, now) for event in events])


def save_surprises(db: sqlite3.Connection, surprises: Iterable[EpsSurprise]) -> None:
    """Store (or update) each quarter's surprise."""
    now = datetime.now(UTC).isoformat()
    rows = [
        (s.symbol, s.period.isoformat(), _text(s.actual), _text(s.estimate), s.surprise_pct, now)
        for s in surprises
    ]
    with db:
        db.executemany(SAVE_SURPRISE_SQL, rows)


def load_earnings(db: sqlite3.Connection, today: date) -> EarningsData:
    """Everything cached: events from KEEP_EVENT_DAYS before today on, every surprise."""
    since = (today - timedelta(days=KEEP_EVENT_DAYS)).isoformat()
    events = tuple(
        EarningsEvent(row[0], date.fromisoformat(row[1]), row[2], *map(_decimal, row[3:]))
        for row in db.execute(LOAD_EVENTS_SQL, (since,))
    )
    surprises = tuple(
        EpsSurprise(row[0], date.fromisoformat(row[1]), _decimal(row[2]), _decimal(row[3]), row[4])
        for row in db.execute(LOAD_SURPRISES_SQL)
    )
    return EarningsData(events, surprises)


def save_round(
    db: sqlite3.Connection, result: FetchResult, day: date, slots: Iterable[str]
) -> EarningsData:
    """Store one fetch round, mark its slots done for day, and return the whole cache."""
    for symbol, events in result.events.items():
        save_events(db, symbol, result.window, events)
    save_surprises(db, result.surprises)
    for slot in slots:
        mark_slot(db, day, slot)
    return load_earnings(db, day)


def mark_slot(db: sqlite3.Connection, day: date, slot: str) -> None:
    """Record that slot's fetch ran on day."""
    with db:
        db.execute(MARK_SQL, (day.isoformat(), slot, datetime.now(UTC).isoformat()))


def slots_done(db: sqlite3.Connection, day: date) -> frozenset[str]:
    """The fetch slots already run on day."""
    return frozenset(row[0] for row in db.execute(SLOTS_SQL, (day.isoformat(),)))


def _event_row(event: EarningsEvent, fetched_at: str) -> tuple[str | None, ...]:
    """An event as its table row (numbers as exact strings)."""
    numbers = (event.eps_estimate, event.eps_actual, event.revenue_estimate, event.revenue_actual)
    return (event.symbol, event.day.isoformat(), event.hour, *map(_text, numbers), fetched_at)


def _text(value: Decimal | None) -> str | None:
    """A Decimal as its exact string; None stays None."""
    return None if value is None else format(value, "f")


def _decimal(value: str | None) -> Decimal | None:
    """A stored number back as a Decimal; None stays None."""
    return None if value is None else Decimal(value)

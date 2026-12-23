"""Earnings flags for triage: a held stock reporting soon, and a fresh report.

- earnings_soon: a held stock's next report is within EARNINGS_WINDOW_DAYS trading days;
  once per symbol per New York day (EarningsFlagger remembers what it raised).
- earnings_reported: a stock's calendar row had no actual EPS at the last fetch and has
  one now; the detail gives the EPS and revenue surprise. Only rows already cached count,
  so the first fetch ever doesn't flag every past report in its window.

Details are written by code from Finnhub's numbers (numbers only, no outside text).
"""

from collections.abc import Iterable, Mapping
from datetime import date, datetime
from decimal import Decimal

from trading_desk.fundamentals.fetch import stock_symbols
from trading_desk.fundamentals.models import (
    AFTER_CLOSE,
    BEFORE_OPEN,
    DURING_MARKET,
    EarningsData,
    EarningsEvent,
    surprise_pct,
)
from trading_desk.fundamentals.window import report_soon, trading_days_until
from trading_desk.watcher import EARNINGS_REPORTED, EARNINGS_SOON, Flag, priority_for

TIMING_WORDS = {
    BEFORE_OPEN: "before open",
    AFTER_CLOSE: "after close",
    DURING_MARKET: "during market",
}
UNKNOWN_TIMING = "unknown"


def timing_words(hour: str) -> str:
    """Finnhub's hour code in words ("before open", ...; "unknown" when not given)."""
    return TIMING_WORDS.get(hour, UNKNOWN_TIMING)


class EarningsFlagger:
    """Raises earnings_soon once per symbol per day (in memory: a restart may raise
    today's again, which only costs one extra triage line)."""

    def __init__(self) -> None:
        self._raised: set[tuple[str, date]] = set()

    def soon(
        self, data: EarningsData, held: Iterable[str], today: date, at: datetime
    ) -> list[Flag]:
        """earnings_soon flags for held stocks reporting soon, not yet raised today."""
        flags = []
        for symbol in stock_symbols(held):
            event = report_soon(data, symbol, today)
            if event is None or (symbol, today) in self._raised:
                continue
            self._raised.add((symbol, today))
            days = trading_days_until(today, event.day)
            detail = f"reports {event.day} {timing_words(event.hour)}, in {days} trading days"
            flags.append(Flag(symbol, EARNINGS_SOON, detail, at, priority_for(EARNINGS_SOON, True)))
        return flags


def reported_flags(
    old: EarningsData,
    new: Mapping[str, tuple[EarningsEvent, ...]],
    held: Iterable[str],
    at: datetime,
) -> list[Flag]:
    """earnings_reported flags: rows cached unreported in old that new has reported.

    Args:
        old: The cache before this fetch.
        new: Symbol -> the events just fetched.
        held: Held symbols (their flags get the held bonus).
        at: When the flags are raised.
    """
    before = {(e.symbol, e.day): e for e in old.events}
    held_keys = set(stock_symbols(held))
    flags = []
    for symbol, events in sorted(new.items()):
        for event in events:
            previous = before.get((symbol, event.day))
            if previous is None or previous.is_reported or not event.is_reported:
                continue
            priority = priority_for(EARNINGS_REPORTED, symbol in held_keys)
            flags.append(Flag(symbol, EARNINGS_REPORTED, _reported_detail(event), at, priority))
    return flags


def _reported_detail(event: EarningsEvent) -> str:
    """'reported <day> <timing>: EPS a vs est e (s%), revenue a vs est e (s%)'."""
    eps = _versus(event.eps_actual, event.eps_estimate)
    text = f"reported {event.day} {timing_words(event.hour)}: EPS {eps}"
    if event.revenue_actual is not None:
        text += f", revenue {_versus(event.revenue_actual, event.revenue_estimate)}"
    return text


def _versus(actual: Decimal | None, estimate: Decimal | None) -> str:
    """'a vs est e (+s%)'; an unknown estimate or surprise shows as unknown."""
    pct = surprise_pct(actual, estimate)
    surprise = "surprise unknown" if pct is None else f"{pct:+.2f}%"
    shown = "unknown" if estimate is None else estimate
    return f"{actual} vs est {shown} ({surprise})"

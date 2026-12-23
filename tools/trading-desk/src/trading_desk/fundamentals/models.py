"""Earnings data as the desk holds it: calendar events, EPS surprises and the cached set.

Filled from Finnhub (parse.py) or desk.db (store.py). Numbers are exact Decimals; None
means Finnhub didn't give one (an estimate nobody made, a report not out yet).
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

PERCENT = Decimal(100)
# Surprise percentages are shown to 2 decimals: finer adds tokens, not judgment.
PCT_PLACES = 2
# Finnhub's timing codes: before the open, after the close, during market hours.
BEFORE_OPEN = "bmo"
AFTER_CLOSE = "amc"
DURING_MARKET = "dmh"
# The free tier gives this many past quarters of EPS surprises.
QUARTERS_SHOWN = 4


@dataclass(frozen=True)
class EarningsEvent:
    """One report on Finnhub's earnings calendar.

    Attributes:
        symbol: Upper-case ticker.
        day: The report date.
        hour: BEFORE_OPEN, AFTER_CLOSE, DURING_MARKET or "" (unknown).
        eps_estimate, eps_actual: EPS (non-GAAP); eps_actual None until reported.
        revenue_estimate, revenue_actual: Revenue in USD; None when not given.
    """

    symbol: str
    day: date
    hour: str
    eps_estimate: Decimal | None
    eps_actual: Decimal | None
    revenue_estimate: Decimal | None = None
    revenue_actual: Decimal | None = None

    @property
    def is_reported(self) -> bool:
        """True once Finnhub has the actual EPS."""
        return self.eps_actual is not None


@dataclass(frozen=True)
class EpsSurprise:
    """One past quarter's EPS against the estimate.

    Attributes:
        symbol: Upper-case ticker.
        period: The fiscal quarter's end date.
        actual, estimate: EPS (None when not given).
        surprise_pct: (actual - estimate) / |estimate| in %, None when either is unknown.
    """

    symbol: str
    period: date
    actual: Decimal | None
    estimate: Decimal | None
    surprise_pct: float | None


@dataclass(frozen=True)
class EarningsData:
    """Every cached earnings row the desk knows.

    Attributes:
        events: Calendar events, any symbol, any date.
        surprises: Past quarters' EPS surprises.
    """

    events: tuple[EarningsEvent, ...] = ()
    surprises: tuple[EpsSurprise, ...] = ()

    def next_report(self, symbol: str, today: date) -> EarningsEvent | None:
        """symbol's first report on or after today that isn't out yet, or None."""
        upcoming = [
            e for e in self.events if e.symbol == symbol and e.day >= today and not e.is_reported
        ]
        return min(upcoming, key=lambda event: event.day, default=None)

    def last_report(self, symbol: str) -> EarningsEvent | None:
        """symbol's latest calendar event that has an actual EPS, or None."""
        reported = [e for e in self.events if e.symbol == symbol and e.is_reported]
        return max(reported, key=lambda event: event.day, default=None)

    def quarters(self, symbol: str) -> tuple[EpsSurprise, ...]:
        """symbol's last QUARTERS_SHOWN EPS surprises, newest first."""
        rows = sorted(
            (s for s in self.surprises if s.symbol == symbol),
            key=lambda surprise: surprise.period,
            reverse=True,
        )
        return tuple(rows[:QUARTERS_SHOWN])


def surprise_pct(actual: Decimal | None, estimate: Decimal | None) -> float | None:
    """(actual - estimate) / |estimate| in %, rounded; None if either is unknown or the
    estimate is 0 (no meaningful percentage)."""
    if actual is None or estimate is None or estimate == 0:
        return None
    return round(float((actual - estimate) / abs(estimate) * PERCENT), PCT_PLACES)

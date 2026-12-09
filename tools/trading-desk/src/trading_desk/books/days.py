"""trading_day / day_start: the US-market (New York) calendar day a moment falls on.

Day-open equity marks are keyed by this day, so a book's day starts at midnight ET,
not UTC (8 pm ET would otherwise roll the day mid-session for crypto books).
"""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

MARKET_TZ = ZoneInfo("America/New_York")


def trading_day(now: datetime) -> date:
    """The ET date of now.

    Raises:
        ValueError: now is naive (its zone would be a guess).
    """
    if now.tzinfo is None:
        raise ValueError("trading_day needs a timezone-aware datetime")
    return now.astimezone(MARKET_TZ).date()


def day_start(now: datetime) -> datetime:
    """Midnight New York time starting now's trading day (timezone-aware).

    Raises:
        ValueError: now is naive.
    """
    return datetime.combine(trading_day(now), time(0), MARKET_TZ)

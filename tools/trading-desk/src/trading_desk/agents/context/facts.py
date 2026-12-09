"""Code-computed price facts for the context pack, so the agents can judge "priced in".

A headline alone says nothing about whether the market already moved on it. These hold
the numbers code works out from market data: a news flag's age and the move since it
was published and since the previous close, and each flagged symbol's day so far. None
means the data wasn't there; the pack shows it as "unknown", never a guess or 0.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

PERCENT = Decimal(100)
SECONDS_PER_MINUTE = 60
# Moves are shown to 2 decimals: finer adds tokens, not judgment.
PCT_PLACES = 2


@dataclass(frozen=True)
class NewsFacts:
    """A news flag's timing and the move since (None = unknown).

    Attributes:
        published_at: When the story was published (timezone-aware UTC).
        age_minutes: Whole minutes from publish to when the pack was built.
        price_at_news: The price at or just before publish.
        move_since_news_pct: % from price_at_news to the last price.
        move_since_close_pct: % from the previous close to the last price.
    """

    published_at: datetime
    age_minutes: int
    price_at_news: Decimal | None
    move_since_news_pct: float | None
    move_since_close_pct: float | None


@dataclass(frozen=True)
class PriceSummary:
    """A flagged symbol's day so far (None = unknown)."""

    symbol: str
    prev_close: Decimal | None
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    last: Decimal | None


def pct_move(start: Decimal | None, end: Decimal | None) -> float | None:
    """% change from start to end, rounded; None if either is unknown or start isn't > 0."""
    if start is None or end is None or start <= 0:
        return None
    return round(float((end - start) / start * PERCENT), PCT_PLACES)


def news_facts(
    published_at: datetime, now: datetime, price_at_news: Decimal | None, day: PriceSummary
) -> NewsFacts:
    """The facts for one news flag.

    Args:
        published_at: The story's publish time.
        now: When the pack is built.
        price_at_news: The price at or just before publish (None = unknown).
        day: The symbol's price summary (its last price and previous close).
    """
    age = max(0, int((now - published_at).total_seconds() // SECONDS_PER_MINUTE))
    return NewsFacts(
        published_at=published_at,
        age_minutes=age,
        price_at_news=price_at_news,
        move_since_news_pct=pct_move(price_at_news, day.last),
        move_since_close_pct=pct_move(day.prev_close, day.last),
    )

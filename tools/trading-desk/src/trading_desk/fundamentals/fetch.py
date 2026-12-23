"""fetch_earnings: one round of Finnhub calls for a set of stock symbols.

Per symbol: the earnings calendar (one call, filtered by symbol so the answer stays small)
and, on the day's first round, the last quarters' EPS surprises (one more call). Crypto
pairs are skipped before any call; ETFs just answer with nothing. One symbol's failure is
logged and skipped; a refused key or a rate limit stops the round (the caller decides
when to try again). Bounded: at most 2 calls per symbol, paced by the client.
"""

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from trading_desk.broker import underlying
from trading_desk.config import CRYPTO_SEPARATOR
from trading_desk.fundamentals.finnhub import (
    FinnhubAuthError,
    FinnhubClient,
    FinnhubError,
    FinnhubRateLimited,
    FinnhubUnreachable,
)
from trading_desk.fundamentals.models import EarningsEvent, EpsSurprise
from trading_desk.fundamentals.parse import parse_calendar, parse_surprises

logger = logging.getLogger(__name__)

CALENDAR_PATH = "/calendar/earnings"
SURPRISES_PATH = "/stock/earnings"
# The calendar window: back far enough to catch last week's reports, ahead far enough to
# show the next quarter's date once the company has set it.
CALENDAR_BACK_DAYS = 7
CALENDAR_AHEAD_DAYS = 90


@dataclass(frozen=True)
class FetchResult:
    """What one round got.

    Attributes:
        window: The calendar's (first, last) day, inclusive.
        events: Symbol -> its calendar events, for every symbol whose calendar call worked
            (an empty tuple is a real "nothing scheduled").
        surprises: Every EPS surprise fetched this round.
        failed: Symbols with a call that failed.
    """

    window: tuple[date, date]
    events: dict[str, tuple[EarningsEvent, ...]]
    surprises: tuple[EpsSurprise, ...]
    failed: tuple[str, ...]


def stock_symbols(symbols: Iterable[str]) -> tuple[str, ...]:
    """The stock symbols among symbols, upper-case, sorted, unique: crypto pairs dropped,
    an OCC option symbol counted as its underlying (its report moves the option too)."""
    return tuple(
        sorted({underlying(s).upper() for s in symbols if s and CRYPTO_SEPARATOR not in s})
    )


def fetch_earnings(
    client: FinnhubClient, symbols: Iterable[str], today: date, with_surprises: bool
) -> FetchResult:
    """Fetch the calendar (and with_surprises, the EPS surprises) for each stock symbol.

    Raises:
        FinnhubAuthError: The key was refused (nothing else will work).
        FinnhubRateLimited: Finnhub said slow down; the round's results are dropped.
        FinnhubUnreachable: A network error or timeout; the round's results are dropped.
    """
    back, ahead = timedelta(days=CALENDAR_BACK_DAYS), timedelta(days=CALENDAR_AHEAD_DAYS)
    window = (today - back, today + ahead)
    events: dict[str, tuple[EarningsEvent, ...]] = {}
    surprises: list[EpsSurprise] = []
    failed: list[str] = []
    for symbol in stock_symbols(symbols):
        try:
            events[symbol] = _calendar(client, symbol, window)
            if with_surprises:
                surprises += _surprises(client, symbol)
        except (FinnhubAuthError, FinnhubRateLimited, FinnhubUnreachable):
            raise
        except (FinnhubError, ValueError) as error:
            logger.warning("finnhub %s skipped: %s", symbol, error)
            failed.append(symbol)
    return FetchResult(window, events, tuple(surprises), tuple(failed))


def _calendar(
    client: FinnhubClient, symbol: str, window: tuple[date, date]
) -> tuple[EarningsEvent, ...]:
    """symbol's calendar events in window."""
    params = {"from": window[0].isoformat(), "to": window[1].isoformat(), "symbol": symbol}
    return parse_calendar(client.get(CALENDAR_PATH, params), symbol)


def _surprises(client: FinnhubClient, symbol: str) -> tuple[EpsSurprise, ...]:
    """symbol's last quarters' EPS surprises."""
    return parse_surprises(client.get(SURPRISES_PATH, {"symbol": symbol}), symbol)

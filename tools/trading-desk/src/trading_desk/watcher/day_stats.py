"""Day stats: previous close, today's open/high/low and last price per symbol (spec 7.9).

The watcher's minute-bar window only reaches back half an hour, so the day's numbers come
from Alpaca's snapshot endpoint: one call per asset class for all the symbols asked about
(IEX feed for stocks, the US crypto feed for crypto), with one book's keys revealed only
in the constructor. Anything Alpaca doesn't give stays None ("unknown" in the pack), never 0.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Protocol

from alpaca.data.enums import DataFeed
from alpaca.data.historical.crypto import CryptoHistoricalDataClient
from alpaca.data.historical.stock import StockHistoricalDataClient
from alpaca.data.requests import CryptoSnapshotRequest, StockSnapshotRequest

from trading_desk.broker import call_sdk, harden_client
from trading_desk.config import Book

# A daily bar that started less than this long ago is today's. Before today's first trade
# (pre-market, weekends) Alpaca's latest daily bar is the last session's, so it gives the
# previous close and today's open/high/low are unknown.
TODAY_WINDOW = timedelta(hours=24)


@dataclass(frozen=True)
class DayStats:
    """One symbol's day so far; None = Alpaca didn't say."""

    prev_close: Decimal | None
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    last: Decimal | None


class DayStatsSource(Protocol):
    """Day stats for symbols. Blocking (run it in a thread); raises BrokerError on failure."""

    def fetch(self, symbols: Sequence[str]) -> dict[str, DayStats]:
        """symbol (as given) -> its stats; symbols Alpaca has nothing for are left out."""
        ...


class AlpacaDayStats:
    """DayStatsSource over Alpaca's snapshot endpoints.

    Args:
        book: The book whose (market data) keys to use.
        clock: The current time (timezone-aware UTC), to tell today's daily bar from the
            last session's.
    """

    def __init__(self, book: Book, clock: Callable[[], datetime]) -> None:
        keys = {"api_key": book.key_id.reveal(), "secret_key": book.secret_key.reveal()}
        self._stocks = StockHistoricalDataClient(**keys)
        self._crypto = CryptoHistoricalDataClient(**keys)
        for client in (self._stocks, self._crypto):
            harden_client(client)
        self._clock = clock
        self._book_name = book.name

    def __repr__(self) -> str:
        return f"AlpacaDayStats(book={self._book_name!r})"

    def fetch(self, symbols: Sequence[str]) -> dict[str, DayStats]:
        """See DayStatsSource. Raises BrokerApiError / BrokerNetworkError (keyless)."""
        stocks = [symbol for symbol in symbols if "/" not in symbol]
        crypto = [symbol for symbol in symbols if "/" in symbol]
        snapshots: dict[str, Any] = {}
        if stocks:
            request = StockSnapshotRequest(symbol_or_symbols=stocks, feed=DataFeed.IEX)
            snapshots |= call_sdk(lambda: self._stocks.get_stock_snapshot(request))
        if crypto:
            request = CryptoSnapshotRequest(symbol_or_symbols=crypto)
            snapshots |= call_sdk(lambda: self._crypto.get_crypto_snapshot(request))
        now = self._clock()
        return {symbol: day_stats(snap, now) for symbol, snap in snapshots.items()}


def day_stats(snapshot: Any, now: datetime) -> DayStats:
    """An SDK Snapshot as DayStats (see TODAY_WINDOW for which daily bar is today's)."""
    daily, previous = snapshot.daily_bar, snapshot.previous_daily_bar
    trade = snapshot.latest_trade
    last = _price(trade.price) if trade is not None else None
    if daily is None or now - daily.timestamp >= TODAY_WINDOW:
        # No session yet today: the latest daily bar (if any) holds the previous close.
        return DayStats(_close(daily), None, None, None, last)
    day = (_price(daily.open), _price(daily.high), _price(daily.low))
    return DayStats(_close(previous), *day, last)


def _close(bar: Any) -> Decimal | None:
    """A bar's close, or None for no bar."""
    return None if bar is None else _price(bar.close)


def _price(value: float) -> Decimal:
    """An SDK float price as Decimal; str() keeps the printed price, not binary noise."""
    return Decimal(str(value))

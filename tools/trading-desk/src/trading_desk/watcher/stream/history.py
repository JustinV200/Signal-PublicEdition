"""Minute bars over REST, for filling the gap a stream reconnect leaves (spec 7.4).

BarHistory is what the stream runner calls; AlpacaBarHistory reads Alpaca's historical bars
(IEX feed for stocks, the US crypto feed for crypto) with one book's keys, revealed only in
the constructor. The SDK models hold floats, so prices go through str() into Decimal (the
printed price, not binary noise), as broker/transport/quotes.py does.
"""

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol

from alpaca.data.enums import DataFeed
from alpaca.data.historical.crypto import CryptoHistoricalDataClient
from alpaca.data.historical.stock import StockHistoricalDataClient
from alpaca.data.requests import CryptoBarsRequest, StockBarsRequest
from alpaca.data.timeframe import TimeFrame

from trading_desk.broker import call_sdk, harden_client
from trading_desk.config import Book
from trading_desk.watcher.market import Bar


class BarHistory(Protocol):
    """Past minute bars. Blocking (the runner calls it in a worker thread); raises on failure."""

    def fetch_bars(self, symbols: Sequence[str], since: datetime) -> list[Bar]:
        """Minute bars for symbols starting at or after since, oldest first."""
        ...


class AlpacaBarHistory:
    """BarHistory over Alpaca's market-data REST API.

    Args:
        book: The book whose (market data) keys to use.
        is_crypto: Crypto bars instead of IEX stock bars.
    """

    def __init__(self, book: Book, is_crypto: bool) -> None:
        keys = {"api_key": book.key_id.reveal(), "secret_key": book.secret_key.reveal()}
        client_type = CryptoHistoricalDataClient if is_crypto else StockHistoricalDataClient
        self._client: Any = client_type(**keys)
        harden_client(self._client)
        self._is_crypto = is_crypto
        self._book_name = book.name

    def __repr__(self) -> str:
        return f"AlpacaBarHistory(book={self._book_name!r}, crypto={self._is_crypto})"

    def fetch_bars(self, symbols: Sequence[str], since: datetime) -> list[Bar]:
        """See BarHistory. Raises BrokerApiError / BrokerNetworkError (keyless)."""
        common = {"symbol_or_symbols": list(symbols), "timeframe": TimeFrame.Minute, "start": since}
        if self._is_crypto:
            request = CryptoBarsRequest(**common)
            bar_set = call_sdk(lambda: self._client.get_crypto_bars(request))
        else:
            request = StockBarsRequest(**common, feed=DataFeed.IEX)
            bar_set = call_sdk(lambda: self._client.get_stock_bars(request))
        bars = [_to_bar(symbol, raw) for symbol, rows in bar_set.data.items() for raw in rows]
        return sorted(bars, key=lambda bar: bar.at)


def _to_bar(symbol: str, raw: Any) -> Bar:
    """An SDK bar model as a Bar."""
    prices = (Decimal(str(value)) for value in (raw.open, raw.high, raw.low, raw.close))
    return Bar(symbol, raw.timestamp, *prices, volume=Decimal(str(raw.volume)))

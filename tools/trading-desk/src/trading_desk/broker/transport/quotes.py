"""QuoteSource: the latest bid/ask for a symbol, so the broker prices orders in code.

The guards trust an order's est_cost fully, so it is never the model's figure: place()
computes it from this quote (orders/pricing.py). AlpacaQuotes reads Alpaca's market-data
API (free IEX feed for stocks; options fall back to the indicative feed without a
subscription). Data calls have their own Alpaca budget, so they don't take trading tokens.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from alpaca.data.enums import DataFeed
from alpaca.data.historical.crypto import CryptoHistoricalDataClient
from alpaca.data.historical.option import OptionHistoricalDataClient
from alpaca.data.historical.stock import StockHistoricalDataClient
from alpaca.data.requests import (
    CryptoLatestQuoteRequest,
    OptionLatestQuoteRequest,
    StockLatestQuoteRequest,
)

from trading_desk.broker.transport.errors import BrokerError
from trading_desk.broker.transport.sdk import call_sdk, harden_client
from trading_desk.config import Book


@dataclass(frozen=True)
class Quote:
    """A latest quote. pricing.py refuses a one-sided (<= 0) or stale one.

    Attributes:
        bid, ask: Prices, exact Decimal.
        at: When the quote was made (timezone-aware UTC).
    """

    bid: Decimal
    ask: Decimal
    at: datetime


class QuoteSource(Protocol):
    """Latest quotes. Implementations raise BrokerError when there's no quote at all."""

    def latest(self, symbol: str, asset_class: str) -> Quote:
        """The latest quote for symbol; asset_class is "equity", "option" or "crypto"."""
        ...


class AlpacaQuotes:
    """QuoteSource over Alpaca's market-data API with one book's keys (never shown).

    Args:
        book: The book whose keys to use.
    """

    def __init__(self, book: Book) -> None:
        keys = {"api_key": book.key_id.reveal(), "secret_key": book.secret_key.reveal()}
        self._stocks = StockHistoricalDataClient(**keys)
        self._crypto = CryptoHistoricalDataClient(**keys)
        self._options = OptionHistoricalDataClient(**keys)
        for client in (self._stocks, self._crypto, self._options):
            harden_client(client)
        self._book_name = book.name

    def __repr__(self) -> str:
        return f"AlpacaQuotes(book={self._book_name!r})"

    def latest(self, symbol: str, asset_class: str) -> Quote:
        if asset_class == "crypto":
            request = CryptoLatestQuoteRequest(symbol_or_symbols=symbol)
            quotes = call_sdk(lambda: self._crypto.get_crypto_latest_quote(request))
        elif asset_class == "option":
            request = OptionLatestQuoteRequest(symbol_or_symbols=symbol)
            quotes = call_sdk(lambda: self._options.get_option_latest_quote(request))
        else:
            request = StockLatestQuoteRequest(symbol_or_symbols=symbol, feed=DataFeed.IEX)
            quotes = call_sdk(lambda: self._stocks.get_stock_latest_quote(request))
        quote = quotes.get(symbol)
        if quote is None:
            raise BrokerError(f"no quote for {symbol}")
        # The SDK models hold floats; str() keeps the printed price, not binary noise.
        bid, ask = Decimal(str(quote.bid_price)), Decimal(str(quote.ask_price))
        return Quote(bid, ask, quote.timestamp)

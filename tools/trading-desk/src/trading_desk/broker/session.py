"""BookBroker: one book's handle on Alpaca, with its rate limit, retries and the desk DB.

Every trading-API call for a book goes through BookBroker.call, so the [trading] rpm budget
and the 429/5xx retry policy apply to all of them in one place.
"""

import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from trading_desk.broker.transport.alpaca_api import AlpacaTradingApi, TradingApi
from trading_desk.broker.transport.errors import BrokerError
from trading_desk.broker.transport.quotes import AlpacaQuotes, QuoteSource
from trading_desk.broker.transport.rate_limit import TokenBucket
from trading_desk.broker.transport.retry import DEFAULT_RETRY, RetryPolicy, call_with_retry
from trading_desk.config import Book, Settings


@dataclass
class BookBroker:
    """Everything the broker functions need for one book.

    Attributes:
        book: The configured book.
        settings: The loaded config (check_order reads the book's preset and limits here).
        api: The book's trading API (AlpacaTradingApi, or a fake in tests).
        db: The open desk.db connection.
        quotes: Latest bid/ask, to price orders in code.
        bucket: The book's rate limiter, shared by every call on this book.
        sleep: Blocks for the given seconds between retries (a no-op in tests).
        retry: The retry policy.
    """

    book: Book
    settings: Settings
    api: TradingApi
    db: sqlite3.Connection
    quotes: QuoteSource
    bucket: TokenBucket
    sleep: Callable[[float], None] = time.sleep
    retry: RetryPolicy = field(default=DEFAULT_RETRY)

    def call[T](self, request: Callable[[], T]) -> T:
        """Run one API request under the rate limit with 429/5xx retries.

        Raises:
            BrokerApiError: Alpaca refused the request, or retries ran out.
        """
        return call_with_retry(request, self.bucket, self.sleep, self.retry)

    def book_id(self) -> int:
        """The book's row id in desk.db.

        Raises:
            BrokerError: The book has no row yet (the books package creates it at start).
        """
        row = self.db.execute("SELECT id FROM books WHERE name = ?", (self.book.name,)).fetchone()
        if row is None:
            raise BrokerError(f"book {self.book.name!r} is not in desk.db")
        return int(row[0])


def connect_book(book: Book, settings: Settings, db: sqlite3.Connection) -> BookBroker:
    """A BookBroker on the book's real Alpaca account (paper or live endpoint by book.mode).

    Args:
        book: The book.
        settings: The loaded config (its trading_rpm sizes the rate limit).
        db: The open desk.db connection.

    Returns:
        The handle. No request is made yet.
    """
    return BookBroker(
        book=book,
        settings=settings,
        api=AlpacaTradingApi(book),
        db=db,
        quotes=AlpacaQuotes(book),
        bucket=TokenBucket(settings.trading_rpm),
    )

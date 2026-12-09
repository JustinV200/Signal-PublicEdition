"""MarketFeeds: the live inputs wired to a Watcher, for the daemon to run as asyncio tasks.

One shared stock stream (IEX) and one crypto stream serve every book, plus the core news
poll when [sources] alpaca_news is on (spec 7.4). Alpaca allows one stream connection per
endpoint per login, so market data logs in once, with the first paper book's keys.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from trading_desk.config import Book, Settings
from trading_desk.watcher.news import AlpacaNewsFeed, NewsPoller
from trading_desk.watcher.stream import (
    CRYPTO_URL,
    STOCK_URL,
    AlpacaBarHistory,
    StreamHooks,
    StreamRunner,
    StreamTarget,
    connect_websocket,
)
from trading_desk.watcher.watcher import Watcher


@dataclass(frozen=True)
class MarketFeeds:
    """The running inputs.

    Attributes:
        streams: name -> runner ("stocks", "crypto").
        news: The news poller, or None when alpaca_news is off.
    """

    streams: dict[str, StreamRunner]
    news: NewsPoller | None

    def stale_sources(self) -> tuple[str, ...]:
        """Names of inputs that are down right now (for the context pack's stale note)."""
        stale = [
            f"{name}_stream" for name, runner in self.streams.items() if not runner.is_connected
        ]
        if self.news is not None and self.news.is_stale:
            stale.append("alpaca_news")
        return tuple(stale)

    async def run(self, watcher: Watcher) -> None:
        """Run every input until cancelled.

        Raises:
            ExceptionGroup: An input crashed (the TaskGroup cancels the rest and raises the
                crash wrapped in a group), so callers catch it with `except*`.
        """
        # A TaskGroup cancels the rest if one input crashes, and raises the crash.
        async with asyncio.TaskGroup() as group:
            for runner in self.streams.values():
                group.create_task(runner.run())
            if self.news is not None:
                group.create_task(self.news.run(watcher.news_symbols, watcher.on_news))


def data_book(settings: Settings) -> Book:
    """The book whose keys market data logs in with: the first paper book, else the first.

    Raises:
        ValueError: No books are configured.
    """
    if not settings.books:
        raise ValueError("market data needs at least one [[books]] entry for its keys")
    return next((book for book in settings.books if book.mode == "paper"), settings.books[0])


def build_feeds(settings: Settings, watcher: Watcher, clock: Callable[[], datetime]) -> MarketFeeds:
    """Wire the real Alpaca streams and news poll to watcher (nothing connects until run).

    Raises:
        ValueError: No books are configured.
    """
    book = data_book(settings)
    streams = {}
    for name, url, symbols, is_crypto in (
        ("stocks", STOCK_URL, watcher.stock_symbols, False),
        ("crypto", CRYPTO_URL, watcher.crypto_symbols, True),
    ):
        target = StreamTarget(name, url, book.key_id, book.secret_key)
        hooks = StreamHooks(
            symbols,
            watcher.on_bar,
            watcher.on_trade,
            AlpacaBarHistory(book, is_crypto),
            clock=clock,
            max_gap=timedelta(minutes=settings.signals.window_bars),
        )
        streams[name] = StreamRunner(target, connect_websocket, hooks)
    news = None
    if settings.sources["alpaca_news"]:
        interval = timedelta(seconds=settings.cadences.news_poll_seconds)
        news = NewsPoller(AlpacaNewsFeed(book), clock, interval)
    return MarketFeeds(streams, news)

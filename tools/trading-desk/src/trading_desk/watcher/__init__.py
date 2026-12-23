"""Public API of trading_desk.watcher: the code-tier market watcher (spec 7.4)."""

from trading_desk.watcher.day_stats import AlpacaDayStats, DayStats, DayStatsSource
from trading_desk.watcher.feeds import MarketFeeds, build_feeds, data_book
from trading_desk.watcher.flags import (
    BIG_MOVE,
    DAY_MOVE,
    EARNINGS_REPORTED,
    EARNINGS_SOON,
    NEAR_STOP,
    NEAR_TARGET,
    NEWS_HIT,
    VOLUME_SPIKE,
    Flag,
    FlagBuffer,
    priority_for,
)
from trading_desk.watcher.market import Bar, Trade
from trading_desk.watcher.news import NewsFeed, NewsItem, NewsPoller
from trading_desk.watcher.signals import SymbolSignals
from trading_desk.watcher.stream import Backoff, StreamHooks, StreamRunner, StreamTarget
from trading_desk.watcher.symbols import SymbolSet
from trading_desk.watcher.watcher import Watcher

__all__ = [
    "BIG_MOVE",
    "DAY_MOVE",
    "EARNINGS_REPORTED",
    "EARNINGS_SOON",
    "NEAR_STOP",
    "NEAR_TARGET",
    "NEWS_HIT",
    "VOLUME_SPIKE",
    "AlpacaDayStats",
    "Backoff",
    "Bar",
    "DayStats",
    "DayStatsSource",
    "Flag",
    "FlagBuffer",
    "MarketFeeds",
    "NewsFeed",
    "NewsItem",
    "NewsPoller",
    "StreamHooks",
    "StreamRunner",
    "StreamTarget",
    "SymbolSet",
    "SymbolSignals",
    "Trade",
    "Watcher",
    "build_feeds",
    "data_book",
    "priority_for",
]

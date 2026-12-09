"""The watcher's core news poll: NewsItem, the NewsFeed protocol, NewsPoller, AlpacaNewsFeed."""

from trading_desk.watcher.news.alpaca_feed import AlpacaNewsFeed
from trading_desk.watcher.news.item import NewsFeed, NewsItem
from trading_desk.watcher.news.poller import NewsPoller

__all__ = ["AlpacaNewsFeed", "NewsFeed", "NewsItem", "NewsPoller"]

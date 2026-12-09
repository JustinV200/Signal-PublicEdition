"""AlpacaNewsFeed: Alpaca's REST news (/v1beta1/news, Benzinga) as a NewsFeed.

Uses alpaca-py's NewsClient in raw mode and reads each story's fields here, so one odd
story is skipped instead of failing the whole poll. Bodies are never requested. Keys are
revealed only in the constructor, straight into the SDK; errors come out keyless (call_sdk).
"""

import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from alpaca.data.historical.news import NewsClient
from alpaca.data.requests import NewsRequest

from trading_desk.broker import call_sdk, harden_client, symbol_key
from trading_desk.config import Book
from trading_desk.watcher.news.item import NewsItem

log = logging.getLogger(__name__)

# Most stories per poll. shortcut: a burst past this in one interval loses the extras;
# page through next_page_token if that ever shows up in the logs.
MAX_STORIES_PER_POLL = 50


class AlpacaNewsFeed:
    """NewsFeed over Alpaca's news API with one book's (market data) keys.

    Args:
        book: The book whose keys to use.
    """

    def __init__(self, book: Book) -> None:
        self._client = NewsClient(
            api_key=book.key_id.reveal(), secret_key=book.secret_key.reveal(), raw_data=True
        )
        harden_client(self._client)
        self._book_name = book.name

    def __repr__(self) -> str:
        return f"AlpacaNewsFeed(book={self._book_name!r})"

    def fetch(self, symbols: Sequence[str], since: datetime) -> list[NewsItem]:
        """Stories on any of symbols since the given time.

        Symbols go out in symbol_key form (no slash).

        Raises:
            BrokerApiError, BrokerNetworkError: The request failed (keyless).
        """
        request = NewsRequest(
            symbols=",".join(symbol_key(symbol) for symbol in symbols),
            start=since,
            limit=MAX_STORIES_PER_POLL,
            include_content=False,
        )
        raw = call_sdk(lambda: self._client.get_news(request))
        stories = raw.get("news", []) if isinstance(raw, dict) else []
        items = [_parse_story(story) for story in stories]
        return [item for item in items if item is not None]


def _parse_story(story: Any) -> NewsItem | None:
    """One raw story as a NewsItem, or None (logged) when a needed field is missing or bad."""
    try:
        news_id = str(story["id"])
        if not news_id.isdigit():  # the id lands in flag detail text, so it must be plain digits
            raise ValueError("news id is not numeric")
        return NewsItem(
            news_id=news_id,
            headline=str(story["headline"]),
            symbols=tuple(str(symbol) for symbol in story.get("symbols") or ()),
            url=str(story.get("url") or ""),
            at=datetime.fromisoformat(story["created_at"]),
        )
    except (KeyError, TypeError, ValueError) as error:
        log.warning("skipped a malformed news story: %s", type(error).__name__)
        return None

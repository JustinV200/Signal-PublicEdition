"""NewsItem: one news story as the watcher keeps it, and the NewsFeed protocol that fetches them.

Only the headline, symbols, link and time are kept, never the body (spec 7.8: raw article
text is dropped). The headline is untrusted outside text: nothing here reads meaning into
it, and it is framed with agents.runtime.frame_untrusted before any model sees it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class NewsItem:
    """One story.

    Attributes:
        news_id: The source's id (dedupe key).
        headline: Untrusted text; never interpreted by code.
        symbols: Tickers the source tagged it with.
        url: Link to the story ("" if none).
        at: When it was published (timezone-aware UTC).
    """

    news_id: str
    headline: str
    symbols: tuple[str, ...]
    url: str
    at: datetime


class NewsFeed(Protocol):
    """A news source. fetch is blocking (it runs in a worker thread); raise on failure."""

    def fetch(self, symbols: Sequence[str], since: datetime) -> list[NewsItem]:
        """Stories tagged with any of symbols, published at or after since."""
        ...

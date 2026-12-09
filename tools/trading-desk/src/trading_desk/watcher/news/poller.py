"""NewsPoller: the core news poll (spec 7.4), every [cadence] news_poll_seconds.

Each poll asks the feed for stories on the streamed and held symbols since the last good
poll (with a little overlap, as stories can show up late), and passes on only ids it hasn't
seen. A failing feed marks the poller stale (the context pack says so, spec 7.4) and the
watcher keeps going; the next good poll clears it.
"""

import asyncio
import logging
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime, timedelta

from trading_desk.broker import BrokerError
from trading_desk.watcher.news.item import NewsFeed, NewsItem

log = logging.getLogger(__name__)

# Re-ask this far before the last good poll: a story can be indexed after its publish time.
POLL_OVERLAP = timedelta(minutes=2)
# Ids remembered for dedupe (a day of Alpaca news is ~600-900 items in all).
MAX_SEEN_IDS = 5000


class NewsPoller:
    """Polls one news feed, dedupes by id and tracks staleness.

    Args:
        feed: The source.
        clock: The current time (timezone-aware UTC).
        interval: The poll interval; the first poll looks back this far.

    Attributes:
        is_stale: True after a failed poll, until the next good one.
        last_error: What the last failure was (keyless), or None.
    """

    def __init__(self, feed: NewsFeed, clock: Callable[[], datetime], interval: timedelta) -> None:
        self._feed = feed
        self._clock = clock
        self._interval = interval
        self._last_good: datetime | None = None
        self._seen: OrderedDict[str, None] = OrderedDict()
        self.is_stale = False
        self.last_error: str | None = None

    async def poll(self, symbols: Sequence[str]) -> list[NewsItem]:
        """One poll. Returns the stories not seen before (none on failure or no symbols)."""
        if not symbols:
            return []
        now = self._clock()
        since = (self._last_good or now - self._interval) - POLL_OVERLAP
        try:
            items = await asyncio.to_thread(self._feed.fetch, list(symbols), since)
        # Any source failure means stale, never a crash (logged in _mark_stale).
        except Exception as error:
            self._mark_stale(error)
            return []
        self._last_good, self.is_stale, self.last_error = now, False, None
        return [item for item in items if self._is_new(item.news_id)]

    async def run(
        self,
        symbols: Callable[[], Sequence[str]],
        on_items: Callable[[list[NewsItem]], None],
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        """Poll forever: symbols() each time, new stories to on_items, then wait an interval."""
        while True:
            items = await self.poll(symbols())
            if items:
                on_items(items)
            await sleep(self._interval.total_seconds())

    def _is_new(self, news_id: str) -> bool:
        """Remember news_id; True the first time it is seen."""
        if news_id in self._seen:
            return False
        self._seen[news_id] = None
        if len(self._seen) > MAX_SEEN_IDS:
            self._seen.popitem(last=False)
        return True

    def _mark_stale(self, error: Exception) -> None:
        """Record a failed poll. Only broker errors (built keyless) show their text."""
        detail = str(error) if isinstance(error, BrokerError) else type(error).__name__
        self.is_stale, self.last_error = True, detail
        log.warning("news poll failed, marked stale: %s", detail)

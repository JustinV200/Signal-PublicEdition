"""ActivityFeed: the rate cap, story dedupe and digest buffer for the through-the-day texts.

It never sends anything itself: the daemon asks it what to send (admit, take_digest) and
sends that through the notifier. Event-loop only, so it needs no lock. Rules:
- News and decision texts share one cap of max_per_hour in any rolling hour. A text over
  the cap is held for the next digest, never dropped. A decision that placed an order
  always goes now (it stands in for the trade text) but still counts toward the cap.
- Passes and held texts go in one digest at most every digest_minutes.
- A story (news id) is texted once per daemon run, however many books or batches see it.
"""

from collections import OrderedDict, deque
from datetime import datetime, timedelta

from trading_desk.config import Notifier as NotifierConfig
from trading_desk.notify.activity import digest_text

HOUR = timedelta(hours=1)
# Story ids remembered for dedupe; the oldest are forgotten past this (a day's news fits).
MAX_SEEN_STORIES = 2000


class ActivityFeed:
    """Decides which news and decision texts go now and which wait for the digest.

    Args:
        config: The [notifier] section (news, decisions, digest_minutes, max_per_hour).
    """

    def __init__(self, config: NotifierConfig) -> None:
        self.config = config
        self._sent: deque[datetime] = deque()
        self._passes: list[str] = []
        # (when held, text): the time shows as the next digest's "since" after a re-queue.
        self._held: list[tuple[datetime, str]] = []
        self._window_start: datetime | None = None
        self._last_digest: datetime | None = None
        self._stories: OrderedDict[str, None] = OrderedDict()

    def is_new_story(self, news_id: str) -> bool:
        """True the first time news_id is seen (and remembers it)."""
        if news_id in self._stories:
            return False
        self._stories[news_id] = None
        if len(self._stories) > MAX_SEEN_STORIES:
            self._stories.popitem(last=False)
        return True

    def admit(self, text: str, now: datetime, *, is_must_send: bool = False) -> bool:
        """True when text should be sent now; False when it was held for the digest.

        Args:
            text: A news or decision text.
            now: The current time (timezone-aware).
            is_must_send: Send even over the cap (a decision that placed an order).
        """
        while self._sent and now - self._sent[0] >= HOUR:
            self._sent.popleft()
        if is_must_send or len(self._sent) < self.config.max_per_hour:
            self._sent.append(now)
            return True
        self._start_window(now)
        self._held.append((now, text))
        return False

    def add_pass(self, line: str, now: datetime) -> None:
        """Queue one pass line (notify.pass_line) for the digest."""
        self._start_window(now)
        self._passes.append(line)

    def take_digest(self, now: datetime) -> str | None:
        """The digest text when one is due (something queued, digest_minutes since the
        first entry queued and since the last digest), clearing what it carries; else None.
        Held texts past its length cap stay queued for the next digest."""
        if self._window_start is None or not (self._passes or self._held):
            return None
        period = timedelta(minutes=self.config.digest_minutes)
        last = self._last_digest
        if now - self._window_start < period or (last is not None and now - last < period):
            return None
        held = [text for _, text in self._held]
        text, held_count = digest_text(self._window_start, self._passes, held)
        # Held texts that didn't fit stay queued, so nothing held is ever dropped.
        self._passes, self._held = [], self._held[held_count:]
        self._window_start = self._held[0][0] if self._held else None
        self._last_digest = now
        return text

    def _start_window(self, now: datetime) -> None:
        """Start the digest window at the first entry queued since the last digest; it
        is due digest_minutes after that, and never sooner than digest_minutes after the
        last digest (so its "since" time is the first entry's, not yesterday's)."""
        if self._window_start is None:
            self._window_start = now

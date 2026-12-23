"""One read served for a minute: a tool's check must not run on every 10 s poll.

The page polls every 10 s and the tab words every 30 s; mail, calendar and rcs (a process or a
network call each) and the desk tools' `check` runs (browser, keyforge, trading desk, vault)
share one read a minute through this cache (a failed read is held the same way, so a failing
Google isn't retried every poll). A provider keeps one cache per instance.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

from signal_console.server.tool_pages.frame import ToolReadError

READ_EVERY_S = 60.0


class MinuteCache[T]:
    """Holds the last read (or its ToolReadError) and serves it until `every_s` has passed."""

    def __init__(self, every_s: float = READ_EVERY_S) -> None:
        self._every = timedelta(seconds=every_s)
        self._held: tuple[datetime, T | ToolReadError] | None = None
        # Concurrent callers (the page poll and the tab poll) share one read.
        self._lock = asyncio.Lock()

    async def get(self, now: datetime, read: Callable[[], Awaitable[T]]) -> T:
        """The held read when it is younger than `every_s` at `now`, else a fresh `read()`.

        Args:
            now: The current time (the provider's clock).
            read: Reads the data; called only when there is nothing fresh to serve.

        Raises:
            ToolReadError: The held or fresh read failed this way. Any other exception
                from `read` propagates and is not held.
        """
        async with self._lock:
            if self._held is None or now - self._held[0] >= self._every:
                try:
                    outcome: T | ToolReadError = await read()
                except ToolReadError as error:
                    outcome = error
                self._held = (now, outcome)
            result = self._held[1]
        if isinstance(result, ToolReadError):
            raise result
        return result

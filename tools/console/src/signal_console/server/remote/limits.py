"""The phone door's counters: a lockout after repeated bad keys, and a cap on sends a minute.

Every remote request arrives from Tailscale's proxy on 127.0.0.1, so there is
no client address to count by: one counter covers the whole door. The keys are
256-bit, so the lockout is for noise and the log, not the only defence.
"""

import time
from collections import deque
from collections.abc import Callable

# 5 bad logins, pairings or device tokens within 10 minutes lock all three for 10 minutes.
MAX_FAILURES = 5
FAILURE_WINDOW_S = 10 * 60.0
LOCKOUT_S = 10 * 60.0
# Phone sends to Claude, at most this many a minute.
MAX_SENDS = 20
SEND_WINDOW_S = 60.0


class SlidingWindow:
    """Counts events in the last `window_s` seconds, up to `limit`."""

    def __init__(self, limit: int, window_s: float, clock: Callable[[], float]) -> None:
        """Start empty.

        Args:
            limit: How many events the window holds before it's full.
            window_s: How far back an event still counts.
            clock: Seconds (tests pass a fake).
        """
        self._limit = limit
        self._window_s = window_s
        self._clock = clock
        self._times: deque[float] = deque()

    def try_add(self) -> bool:
        """Count one event now, unless the window is full. Returns whether it was counted."""
        now = self._clock()
        while self._times and self._times[0] <= now - self._window_s:
            self._times.popleft()
        if len(self._times) >= self._limit:
            return False
        self._times.append(now)
        return True

    def clear(self) -> None:
        """Forget every counted event."""
        self._times.clear()


class FailureLock:
    """Locks the door's key checks for LOCKOUT_S once MAX_FAILURES fail within FAILURE_WINDOW_S."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Start unlocked; `clock` is seconds (tests pass a fake)."""
        self._clock = clock
        self._failures = SlidingWindow(MAX_FAILURES - 1, FAILURE_WINDOW_S, clock)
        self._locked_until = 0.0

    def is_locked(self) -> bool:
        """True while a lockout runs."""
        return self._clock() < self._locked_until

    def record_failure(self) -> None:
        """Count a bad key; the MAX_FAILURES-th inside the window starts a lockout."""
        if not self._failures.try_add():
            self._locked_until = self._clock() + LOCKOUT_S
            self._failures.clear()

"""TokenBucket: keeps one Alpaca account's trading-API calls under [trading] rpm.

Every call for a book (orders, account and position reads) takes one token from that
book's bucket, so the whole budget is shared and respected centrally (spec section 12).
Thread-safe: the daemon may run broker calls in worker threads.
"""

import threading
import time
from collections.abc import Callable

SECONDS_PER_MINUTE = 60.0


class TokenBucket:
    """A token bucket refilled at rpm tokens per minute, holding at most rpm tokens.

    Args:
        rpm: Requests allowed per minute (>= 1).
        clock: Monotonic seconds; injectable for tests.
        sleep: Blocks for the given seconds; injectable for tests.

    Raises:
        ValueError: rpm below 1.
    """

    def __init__(
        self,
        rpm: int,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if rpm < 1:
            raise ValueError(f"rpm must be at least 1, got {rpm}")
        self._capacity = float(rpm)
        self._per_second = rpm / SECONDS_PER_MINUTE
        self._tokens = float(rpm)
        self._clock = clock
        self._sleep = sleep
        self._updated = clock()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        """Take one token, sleeping until one is free."""
        while True:
            with self._lock:
                wait = self._take_or_wait()
            if wait <= 0:
                return
            self._sleep(wait)

    def _take_or_wait(self) -> float:
        """Refill, then take a token (returns 0) or return the seconds until one is due."""
        now = self._clock()
        elapsed = max(now - self._updated, 0.0)
        self._tokens = min(self._capacity, self._tokens + elapsed * self._per_second)
        self._updated = now
        if self._tokens >= 1:
            self._tokens -= 1
            return 0.0
        return (1 - self._tokens) / self._per_second

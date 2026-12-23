"""ViewerPresence: whether someone is looking at a console page right now (plan D8).

Being subscribed to the event stream doesn't count, because the console
bridge and audiohub are always connected. Instead the console reports whether
a desktop or phone page has an open stream, on every change and as a
heartbeat every 30 s. A report of "present" stays fresh for PRESENCE_TTL_S;
after that, or after a report of "not present", approvals fall back to the
desktop dialog.
"""

import time
from collections.abc import Callable

# Three missed 30 s heartbeats and the viewer counts as gone.
PRESENCE_TTL_S = 90.0


class ViewerPresence:
    """The console's latest viewer report and when it arrived."""

    def __init__(
        self, clock: Callable[[], float] = time.monotonic, ttl_s: float = PRESENCE_TTL_S
    ) -> None:
        """Start with no report, so no one counts as watching.

        Args:
            clock: Seconds on a monotonic clock; tests pass a fake.
            ttl_s: How long a "present" report stays fresh.
        """
        self._clock = clock
        self._ttl_s = ttl_s
        self._reported_present_at: float | None = None

    def report(self, is_present: bool) -> None:
        """Record the console's report: a page is open (True) or none is (False)."""
        self._reported_present_at = self._clock() if is_present else None

    @property
    def is_fresh(self) -> bool:
        """True while the last report said "present" and is younger than the TTL."""
        reported_at = self._reported_present_at
        return reported_at is not None and self._clock() - reported_at < self._ttl_s

"""Collect on a thread of its own, so a slow collection never holds up the report pass.

Part of membership/report/collect. A collection takes 10 s or more, and the pass also drops what
belongs to rooms we left and sends unticks. At most one collection runs at a time. The thread is
a daemon, so shutting down never waits for it.
"""

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)
COLLECT_EVERY_S = 3600

Start = Callable[[Callable[[], None]], None]  # runs a job; a test passes its own


def start_thread(job: Callable[[], None]) -> None:
    """Run `job` on a new daemon thread."""
    threading.Thread(target=job, name="report-collect", daemon=True).start()


class BackgroundCollector:
    """The latest facts, refreshed hourly. `refresh` is called by one thread only."""

    def __init__(
        self,
        collect: Callable[[Path], dict[str, Any]],
        fallback: dict[str, Any],
        start: Start = start_thread,
    ) -> None:
        self.facts: dict[str, Any] | None = None  # None until the first collection ends
        self._collect = collect
        self._fallback = fallback
        self._start = start
        self._collected_at = 0.0
        self._running = False
        self._failing = False

    def refresh(self, home: Path, clock: Callable[[], float]) -> None:
        """Start a collection if the facts are stale and none is running."""
        age = clock() - self._collected_at  # negative: the clock was set back
        if self._running or (self.facts is not None and 0 <= age < COLLECT_EVERY_S):
            return
        self._running = True
        try:
            self._start(lambda: self._run(home, clock))
        except RuntimeError as error:  # no thread to be had: the next refresh tries again
            log.warning("report: can't start collecting: %s", error)
            self._running = False

    def _run(self, home: Path, clock: Callable[[], float]) -> None:
        """Collect once. A failure keeps the old facts (`fallback` if there are none)."""
        try:
            self.facts = self._collect(home)
            self._failing = False
        except Exception:  # whatever a collector raises, reports must go on
            if not self._failing:  # once per failing streak
                log.exception("report: collecting failed; keeping what we had")
            self._failing = True
            self.facts = self.facts or self._fallback
        finally:
            self._collected_at = clock()
            self._running = False

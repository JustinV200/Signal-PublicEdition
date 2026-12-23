"""The feed's activity rows, capped by kind, so one member can't push the rest out of the log.

Part of rooms/bridge/feed. The counts are kept in memory only.
"""

from collections.abc import Callable

ROWS_PER_HOUR = 20  # of each kind, across all pages; then one MORE_WORDS row
WINDOW_S = 3600.0
EXEMPT_KINDS = frozenset({"kicked"})  # only those with the power to kick can make them
MORE_WORDS = "more changes in rooms"

# Adds (kind, text) rows to the Rooms activity log in one write.
Record = Callable[[list[tuple[str, str]]], None]


class RowLog:
    """Writes each page's rows at once, at most ROWS_PER_HOUR of a kind an hour."""

    def __init__(self, record: Record, clock: Callable[[], float]) -> None:
        """`clock` is seconds that only move forward."""
        self._record, self._clock = record, clock
        self._hours: dict[str, tuple[float, int]] = {}  # kind -> (hour began, rows asked for)

    def write(self, lines: list[tuple[str, str]]) -> None:
        """Record one page's (kind, text) rows, without those over their kind's limit."""
        now = self._clock()
        hours = dict(self._hours)
        kept: list[tuple[str, str]] = []
        for kind, text in lines:
            if kind in EXEMPT_KINDS:
                kept.append((kind, text))
                continue
            began, count = hours.get(kind, (now, 0))
            if now - began >= WINDOW_S:
                began, count = now, 0
            hours[kind] = (began, count + 1)
            if count < ROWS_PER_HOUR:
                kept.append((kind, text))
            elif count == ROWS_PER_HOUR:
                kept.append((kind, MORE_WORDS))
        if kept:
            self._record(kept)
        self._hours = hours  # after the write: a page that failed is counted when it returns

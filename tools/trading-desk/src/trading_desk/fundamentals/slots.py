"""The day's fetch slots (New York time) and which one is due: pure functions of the time.

- morning (06:00): the full fetch, calendar and EPS surprises, well before the 09:00
  pre-market decisions. It always runs first, whenever the desk starts that day.
- after_open (10:00): the calendar again, for the actuals of reports out before the open.
- after_close (17:00): the calendar again, for reports out after the close.

A slot runs at most once per day (marked in desk.db). After a late start only the latest
slot that has passed runs (it covers the earlier ones), so a restart never refetches.
"""

from datetime import time

MORNING = "morning"
AFTER_OPEN = "after_open"
AFTER_CLOSE = "after_close"
SLOTS = ((time(6, 0), MORNING), (time(10, 0), AFTER_OPEN), (time(17, 0), AFTER_CLOSE))


def due_slot(now: time, done: frozenset[str]) -> tuple[str, frozenset[str]] | None:
    """The slot to run at New York time now, given the slots done today.

    Returns:
        (the slot to run, every slot it covers: mark them all done after it runs), or
        None when nothing is due. The morning slot comes first if it hasn't run today.
    """
    passed = frozenset(slot for at, slot in SLOTS if now >= at)
    if not passed:
        return None
    if MORNING not in done:
        return MORNING, passed
    latest = next(slot for at, slot in reversed(SLOTS) if slot in passed)
    return None if latest in done else (latest, passed)

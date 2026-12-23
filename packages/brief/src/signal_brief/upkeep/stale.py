"""Stale waits: open waits nobody has touched for a while, or marked stale by hand.

Stale is derived, never written for age. "Untouched" means the entry's last log
line: an unchanged re-log writes nothing so it doesn't touch the entry, and
reopen does. Both times are aware (from_iso makes a naive one local), so DST
doesn't matter. A snooze's end counts as a touch, so a wait doesn't wake already stale.
"""

from datetime import datetime, timedelta

from signal_brief.log import STALE_REASON, Entry


def is_stale(entry: Entry, now: datetime, after: timedelta) -> bool:
    """Whether an open wait is marked stale or last touched at least `after` ago.

    A closed entry or another kind is never stale, and neither is a future `at`
    (clock skew), since then `now - at` is negative.
    """
    touched = max(entry.at, entry.snoozed_until or entry.at)
    return entry.is_open_wait and (entry.reason == STALE_REASON or now - touched >= after)

"""Snoozed waits: open waits the owner put off until a time, left out of every count till then.

Nothing is written when a snooze ends; `is_snoozed` just turns false once `now` passes it.
"""

from datetime import datetime, timedelta

from signal_brief.log import Entry

MAX_SNOOZE = timedelta(days=30)


def is_snoozed(entry: Entry, now: datetime) -> bool:
    """An open wait whose snoozed_until is still ahead of now."""
    return entry.is_open_wait and entry.snoozed_until is not None and entry.snoozed_until > now

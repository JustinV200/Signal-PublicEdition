"""find_due: which slot of a time trigger to run now, and whether older ones were missed.

Every tick asks, per item, for the slots after its anchor (the time up to which its slots
are handled) up to now. Only the latest slot runs, and only if it's less than the
catch-up window late (12 hours by default), so a PC that was off runs a missed item once
at start; a slot older than the window is reported as missed instead. The same rule
covers a PC that slept: the daemon simply wakes to late slots.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo

# The time trigger's next_runs(spec, after, count, tz): times strictly after `after`.
NextRuns = Callable[[dict, datetime, int, tzinfo | None], list[datetime]]
# Slots asked for at a time while walking a window.
BATCH = 64


@dataclass(frozen=True)
class Due:
    """What to do for one item this tick.

    Attributes:
        run_at: The slot to run now (the latest one inside the catch-up window), or None.
        missed_at: The earliest slot too late to run, or None if none was missed.
    """

    run_at: datetime | None = None
    missed_at: datetime | None = None


def find_due(
    trigger: dict, next_runs: NextRuns, anchor: datetime, now: datetime, catchup: timedelta
) -> Due:
    """The slots of `trigger` in (anchor, now], split into one to run and missed ones.

    Args:
        trigger: A valid time trigger.
        next_runs: Its kind's next_runs.
        anchor: Slots at or before this are already handled.
        now: The tick's time.
        catchup: How late a slot may be and still run.
    """
    first = next_runs(trigger, anchor, 1, None)
    if not first or _utc(first[0]) > _utc(now):
        return Due()
    cutoff = now - catchup
    missed = first[0] if _utc(first[0]) <= _utc(cutoff) else None
    start = max(anchor, cutoff, key=_utc)
    return Due(run_at=_latest_until(trigger, next_runs, start, now), missed_at=missed)


def _latest_until(
    trigger: dict, next_runs: NextRuns, start: datetime, now: datetime
) -> datetime | None:
    """The last slot in (start, now], walking it a batch at a time."""
    latest = None
    while True:
        due = [run for run in next_runs(trigger, start, BATCH, None) if _utc(run) <= _utc(now)]
        if due:
            latest = due[-1]
        if len(due) < BATCH:
            return latest
        start = due[-1]


def _utc(moment: datetime) -> datetime:
    # Compare in UTC: two times sharing one tzinfo compare by wall clock across DST.
    return moment.astimezone(UTC)

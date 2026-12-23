"""shortest_gap_minutes: the closest two runs of a cron expression get, in wall-clock minutes.

Every matched day runs at the same times (the hour and minute fields don't depend on the
day), so two gaps cover every case: the smallest gap between times within one day, and
the gap across midnight from one matched day's last run to the next day's first, which
only happens when two matched days are adjacent.
"""

from datetime import date, timedelta

from signal_scheduler.triggers.time.cron import Cron, times_on

MINUTES_PER_DAY = 24 * 60


def shortest_gap_minutes(cron: Cron, first_day: date, horizon_days: int) -> int | None:
    """The smallest gap between consecutive runs within `horizon_days` from `first_day`.

    Returns:
        The gap in minutes (the whole horizon if it runs only once in it), or None if no
        day in the horizon matches, so it never runs.
    """
    days = [first_day + timedelta(days=offset) for offset in range(horizon_days)]
    matched = [day for day in days if times_on(cron, day)]
    if not matched:
        return None
    # Gaps are wall-clock minutes, so on a spring-forward day one can be shorter in real time.
    clock = [hour * 60 + minute for hour, minute in times_on(cron, matched[0])]
    gaps = [later - earlier for earlier, later in zip(clock, clock[1:], strict=False)]
    pairs = zip(matched, matched[1:], strict=False)
    if any(later - earlier == timedelta(days=1) for earlier, later in pairs):
        gaps.append(MINUTES_PER_DAY - clock[-1] + clock[0])
    return min(gaps, default=horizon_days * MINUTES_PER_DAY)

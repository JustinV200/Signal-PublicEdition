"""next_runs: the next run times of a valid time trigger.

Calendar schedules (daily, weekly, monthly, cron) are walked day by day in local wall time,
so "8:00 AM" stays 8:00 AM across a DST change. An "every N minutes/hours" repeat counts
real elapsed time from its start instead, so it keeps its spacing across the change.
"""

import calendar
from collections.abc import Callable
from datetime import date, datetime, time, timedelta, tzinfo

from signal_scheduler.checks import CheckContext
from signal_scheduler.triggers.time.cron import parse_cron, times_on
from signal_scheduler.triggers.time.wallclock import (
    LOCAL_DATETIME_FORMAT,
    as_utc,
    local_date,
    parse_clock,
    parse_local,
    to_aware,
)

WEEKDAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
# How far ahead to look for runs. Eight years covers a cron that only runs on 29 February.
HORIZON_DAYS = 366 * 8

# A day -> the (hour, minute) times a calendar schedule runs on it.
DayPlan = Callable[[date], list[tuple[int, int]]]


def next_runs(spec: dict, after: datetime, count: int, tz: tzinfo | None = None) -> list[datetime]:
    """The next `count` run times strictly after `after`.

    Args:
        spec: A time trigger that has passed validation.
        after: An aware time to start from.
        count: How many runs to return at most.
        tz: The zone the trigger's wall times are in (None: this PC's zone).

    Returns:
        Aware times, earliest first; fewer than `count` if the schedule ends (a past
        one-off) or never runs inside the look-ahead horizon.
    """
    schedule = spec["schedule"]
    if schedule == "once":
        run = to_aware(parse_local(spec["at"]), tz)
        return [run] if as_utc(run) > as_utc(after) and count > 0 else []
    if schedule == "every":
        return _interval_runs(spec, after, count, tz)
    return _calendar_runs(_day_plan(spec), after, count, tz)


def pin_start(spec: dict, ctx: CheckContext) -> dict:
    """An "every" trigger without a start, given one at the save time so its runs stay put;
    any other spec unchanged."""
    if spec["schedule"] != "every" or "start" in spec:
        return spec
    return {**spec, "start": ctx.now.astimezone(ctx.tz).strftime(LOCAL_DATETIME_FORMAT)}


def interval_minutes(spec: dict) -> int:
    """An "every" trigger's spacing in minutes."""
    return spec["minutes"] if "minutes" in spec else spec["hours"] * 60


def _interval_runs(spec: dict, after: datetime, count: int, tz: tzinfo | None) -> list[datetime]:
    step = timedelta(minutes=interval_minutes(spec))
    after_utc = as_utc(after)
    # Without a start, the repeat counts from `after` (a preview of an unsaved item).
    anchor = as_utc(to_aware(parse_local(spec["start"]), tz)) if "start" in spec else after_utc
    # The first anchor + k * step strictly after `after`.
    first = anchor if anchor > after_utc else anchor + step * ((after_utc - anchor) // step + 1)
    return [(first + step * index).astimezone(tz) for index in range(count)]


def _day_plan(spec: dict) -> DayPlan:
    schedule = spec["schedule"]
    if schedule == "cron":
        cron = parse_cron(spec["cron"])
        return lambda day: times_on(cron, day)
    clock = [parse_clock(spec["time"])]
    if schedule == "daily":
        return lambda day: clock
    if schedule == "weekly":
        weekdays = {WEEKDAY_KEYS.index(key) for key in spec["days"]}
        return lambda day: clock if day.weekday() in weekdays else []
    # monthly: a day past the month's end (the 31st in April) runs on its last day.
    wanted = spec["day"]
    return lambda day: clock if day.day == min(wanted, _month_length(day)) else []


def _month_length(day: date) -> int:
    return calendar.monthrange(day.year, day.month)[1]


def _calendar_runs(plan: DayPlan, after: datetime, count: int, tz: tzinfo | None) -> list[datetime]:
    runs: list[datetime] = []
    after_utc = as_utc(after)
    first_day = local_date(after, tz)
    for offset in range(HORIZON_DAYS):
        day = first_day + timedelta(days=offset)
        for hour, minute in plan(day):
            run = to_aware(datetime.combine(day, time(hour, minute)), tz)
            # Skip times already passed, and a gap time that lands on a later real one.
            if as_utc(run) <= after_utc or (runs and as_utc(run) <= as_utc(runs[-1])):
                continue
            runs.append(run)
            if len(runs) >= count:
                return runs
    return runs

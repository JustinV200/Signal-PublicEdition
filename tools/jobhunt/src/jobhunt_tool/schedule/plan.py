"""Which times runs start, and when the next one is. Pure: callers pass the clock in."""

from datetime import datetime, time, timedelta

from jobhunt_tool.settings import DAYS, ScheduleSettings, Settings

# How many days ahead next_run looks before giving up.
SEARCH_DAYS = 8


def clock_minutes(hhmm: str) -> int:
    """'09:30' -> 570."""
    return int(hhmm[:2]) * 60 + int(hhmm[3:])


def plan_times(schedule: ScheduleSettings) -> list[str]:
    """Sorted HH:MM run times. Every mode expands start..end in steps of every_hours."""
    if schedule.mode == "times":
        return sorted(schedule.times)
    step, end = schedule.every_hours * 60, clock_minutes(schedule.end)
    first = clock_minutes(schedule.start)
    return [f"{m // 60:02d}:{m % 60:02d}" for m in range(first, end + 1, step)]


def plan_for(schedule: ScheduleSettings) -> dict:
    """The plan install-schedule.ps1 applies: run times, the allowed days, and whether all 7."""
    days = [d for d in DAYS if d in schedule.days]
    return {"times": plan_times(schedule), "days": days, "daily": days == list(DAYS)}


def next_run(settings: Settings, now: datetime, only: str | None = None) -> datetime | None:
    """The next run after `now` (aware, local), or None.

    `only` limits it to one HH:MM slot. None when the paused flag is on, or nothing is found in
    8 days. A future `pause.until` starts the search at that date, 00:00. Task state is the
    caller's business. shortcut: the result keeps `now`'s UTC offset, so a DST change inside
    the 8 days is an hour off; fix when a run time near a changeover matters.
    """
    if settings.pause.paused:
        return None
    floor = now
    until = settings.pause.until_after(now.date())
    if until:
        floor = datetime.combine(until, time(0), tzinfo=now.tzinfo)
    slots = [only] if only else plan_times(settings.schedule)
    for offset in range(SEARCH_DAYS):
        day = floor.date() + timedelta(days=offset)
        if DAYS[day.weekday()] not in settings.schedule.days:
            continue
        for slot in slots:
            candidate = datetime.combine(day, time(int(slot[:2]), int(slot[3:])), now.tzinfo)
            if candidate > now and candidate >= floor:
                return candidate
    return None

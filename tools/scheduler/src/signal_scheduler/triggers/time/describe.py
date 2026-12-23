"""describe: a valid time trigger in plain words ("Weekdays at 8:00 AM")."""

from signal_scheduler.triggers.time.recurrence import WEEKDAY_KEYS, interval_minutes
from signal_scheduler.triggers.time.wallclock import parse_clock, parse_local, say_clock, say_moment

WEEKDAY_PLURALS = [
    "Mondays",
    "Tuesdays",
    "Wednesdays",
    "Thursdays",
    "Fridays",
    "Saturdays",
    "Sundays",
]
# Day sets with their own name.
NAMED_DAY_SETS = {
    frozenset(range(5)): "Weekdays",
    frozenset({5, 6}): "Weekends",
    frozenset(range(7)): "Every day",
}
ORDINAL_SUFFIXES = {1: "st", 2: "nd", 3: "rd"}
SHORTEST_MONTH = 28
MINUTES_PER_HOUR = 60


def describe(spec: dict) -> str:
    """The trigger in words, for previews, lists and the schedule frame."""
    schedule = spec["schedule"]
    if schedule == "once":
        return f"Once on {say_moment(parse_local(spec['at']))}"
    if schedule == "every":
        return _say_interval(interval_minutes(spec))
    if schedule == "cron":
        return f"On the cron schedule {spec['cron']}"
    at = say_clock(*parse_clock(spec["time"]))
    if schedule == "daily":
        return f"Every day at {at}"
    if schedule == "weekly":
        return f"{_say_days(spec['days'])} at {at}"
    day = spec["day"]
    shorter = " (the last day in shorter months)" if day > SHORTEST_MONTH else ""
    return f"Monthly on the {_ordinal(day)} at {at}{shorter}"


def _say_interval(minutes: int) -> str:
    if minutes % MINUTES_PER_HOUR:
        return f"Every {minutes} minutes"
    hours = minutes // MINUTES_PER_HOUR
    return "Every hour" if hours == 1 else f"Every {hours} hours"


def _say_days(days: list[str]) -> str:
    indexes = sorted({WEEKDAY_KEYS.index(day) for day in days})
    named = NAMED_DAY_SETS.get(frozenset(indexes))
    if named:
        return named
    names = [WEEKDAY_PLURALS[index] for index in indexes]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _ordinal(number: int) -> str:
    # 11th to 13th break the 1st/2nd/3rd pattern.
    suffix = "th" if 11 <= number % 100 <= 13 else ORDINAL_SUFFIXES.get(number % 10, "th")
    return f"{number}{suffix}"

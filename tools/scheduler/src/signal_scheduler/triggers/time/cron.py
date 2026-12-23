"""A 5-field cron parser (minute hour day month weekday) and its per-day run times.

Supports `*`, numbers, ranges `a-b`, steps `*/n`, `a-b/n` and `a/n`, lists, and three-letter
month and weekday names. Weekday 0 and 7 are both Sunday. As in Vixie cron, when both the
day and the weekday are restricted, a day matches if either does.
"""

from dataclasses import dataclass
from datetime import date

MONTH_NAMES = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
WEEKDAY_NAMES = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"]

# (field name, lowest, highest, names for lowest onward)
FIELDS = [
    ("minute", 0, 59, None),
    ("hour", 0, 23, None),
    ("day", 1, 31, None),
    ("month", 1, 12, MONTH_NAMES),
    ("weekday", 0, 7, WEEKDAY_NAMES),
]
SUNDAY_ALIAS = 7


class CronError(ValueError):
    """The expression isn't valid; the message says why in words."""


@dataclass(frozen=True)
class Cron:
    """A parsed expression: the allowed values of each field."""

    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]  # 0 = Sunday
    is_any_day: bool
    is_any_weekday: bool


def parse_cron(text: str) -> Cron:
    """Parse a 5-field cron expression.

    Raises:
        CronError: Wrong field count, a bad token or a value out of range.
    """
    parts = text.split()
    if len(parts) != len(FIELDS):
        raise CronError(f"Use 5 fields (minute hour day month weekday); this has {len(parts)}.")
    values = [_parse_field(part, spec) for part, spec in zip(parts, FIELDS, strict=True)]
    weekdays = frozenset(0 if day == SUNDAY_ALIAS else day for day in values[4])
    return Cron(
        minutes=values[0],
        hours=values[1],
        days=values[2],
        months=values[3],
        weekdays=weekdays,
        # A field starting with "*" (even "*/2") makes the day match an AND (see _day_matches).
        is_any_day=parts[2].startswith("*"),
        is_any_weekday=parts[4].startswith("*"),
    )


def times_on(cron: Cron, day: date) -> list[tuple[int, int]]:
    """The (hour, minute) times the expression runs on `day`, earliest first."""
    if day.month not in cron.months or not _day_matches(cron, day):
        return []
    return [(hour, minute) for hour in sorted(cron.hours) for minute in sorted(cron.minutes)]


def _day_matches(cron: Cron, day: date) -> bool:
    cron_weekday = (day.weekday() + 1) % 7  # Python's Monday=0 -> cron's Sunday=0
    day_ok = day.day in cron.days
    weekday_ok = cron_weekday in cron.weekdays
    # Vixie cron: a field starting with "*" (even "*/2") still filters by its own values,
    # but it turns the day/weekday OR into an AND.
    if cron.is_any_day or cron.is_any_weekday:
        return day_ok and weekday_ok
    return day_ok or weekday_ok


def _parse_field(part: str, spec: tuple) -> frozenset[int]:
    values: set[int] = set()
    for item in part.split(","):
        values.update(_parse_item(item, spec))
    return frozenset(values)


def _parse_item(item: str, spec: tuple) -> range:
    name, low, high, _ = spec
    span, _, step_text = item.partition("/")
    step = _parse_number(step_text, spec) if step_text else 1
    if step_text and step < 1:
        raise CronError(f"The {name} field's step '{step_text}' must be 1 or more.")
    if span == "*":
        start, end = low, high
    elif "-" in span:
        start_text, _, end_text = span.partition("-")
        start, end = _parse_value(start_text, spec), _parse_value(end_text, spec)
        if start > end:
            raise CronError(f"The {name} field's range '{span}' runs backwards.")
    else:
        start = _parse_value(span, spec)
        # "a/n" means a, a+n, ... up to the field's top, as in Vixie cron.
        end = high if step_text else start
    return range(start, end + 1, step)


def _parse_value(text: str, spec: tuple) -> int:
    name, low, high, names = spec
    if names and text.lower() in names:
        return low + names.index(text.lower())
    value = _parse_number(text, spec)
    if not low <= value <= high:
        raise CronError(f"The {name} field's '{text}' is out of range ({low} to {high}).")
    return value


def _parse_number(text: str, spec: tuple) -> int:
    if not text.isdigit():
        raise CronError(f"The {spec[0]} field's '{text}' isn't a number.")
    return int(text)

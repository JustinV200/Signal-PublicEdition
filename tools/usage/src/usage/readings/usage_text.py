"""Parse the text `claude -p "/usage"` prints into plan windows.

Only the "Current week ..." / "Current session ..." lines are read, for example
`Current week (all models): 40% used · day 3 of 7 · resets Jan 10, 9am (UTC)`.
The rest of the output (the "What's contributing" section) is ignored.
"""

import contextlib
import re
from datetime import datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo

USAGE_LINE = re.compile(
    r"^Current ([^(:]*?)\s*(?:\(([^)]*)\))?:\s*(\d+(?:\.\d+)?)% used.*?resets (.+)$"
)
# `Jan 10, 9am (UTC)`, or just `3pm (UTC)`; date and zone optional.
RESET_TEXT = re.compile(
    r"^(?:([A-Z][a-z]{2}) (\d{1,2}),? )?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\s*(?:\(([^)]*)\))?",
    re.IGNORECASE,
)
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
LABEL_WINDOWS = (("all models", "seven_day"), ("fable", "fable_week"))
FIVE_HOUR_WORDS = ("5-hour", "5h")


def parse_usage_text(text: str, now: datetime) -> dict[str, dict[str, float]]:
    """The windows `parse_usage` finds, without its list of skipped lines."""
    return parse_usage(text, now)[0]


def parse_usage(text: str, now: datetime) -> tuple[dict[str, dict[str, float]], list[str]]:
    """(windows, skipped): windows maps seven_day/fable_week/five_hour to utilization 0-1 and epoch.

    `skipped` holds the "Current ..." lines that couldn't be read (bad shape or reset time).
    A label we deliberately don't track (say "Opus") isn't skipped, just ignored.

    Args:
        text: The CLI's stdout.
        now: The current time (aware), to pick the reset's year or day.

    Raises:
        ValueError: No known usage line parsed (the CLI's wording may have changed).
    """
    windows: dict[str, dict[str, float]] = {}
    skipped: list[str] = []
    for line in (raw.strip() for raw in text.splitlines()):
        found = USAGE_LINE.match(line)
        name = found and _window_name(found.group(1), found.group(2) or "")
        if found and name is None:
            continue
        resets_at = found and _parse_reset(found.group(4), now)
        if found and name and resets_at is not None:
            windows[name] = {"utilization": float(found.group(3)) / 100, "resets_at": resets_at}
        elif line.startswith("Current "):
            skipped.append(line)
    if not windows:
        raise ValueError("no known usage line in the /usage output")
    return windows, skipped


def _window_name(kind: str, label: str) -> str | None:
    """The stored window a line is about, or None for a label we don't track."""
    label = f"{kind} {label}".lower()
    if "session" in label or any(word in label for word in FIVE_HOUR_WORDS):
        return "five_hour"
    return next((name for text, name in LABEL_WINDOWS if text in label), None)


def _parse_reset(text: str, now: datetime) -> int | None:
    """The reset's epoch seconds, or None when the text isn't a time we understand."""
    found = RESET_TEXT.match(text.strip())
    if not found:
        return None
    month_text, day, hour, minute, meridiem, zone_name = found.groups()
    if not 1 <= int(hour) <= 12:
        return None
    hour_24 = int(hour) % 12 + (12 if meridiem.lower() == "pm" else 0)
    zone = _zone(zone_name, now)
    local = now.astimezone(zone)
    try:
        if month_text is None:
            moment = local.replace(hour=hour_24, minute=int(minute or 0), second=0, microsecond=0)
            moment = moment if moment > local else moment + timedelta(days=1)
            return int(moment.timestamp())
        month = MONTHS.index(month_text.lower()) + 1
        # No year is printed: this year, or next when this year's date is long past (Dec -> Jan).
        for year in (local.year, local.year + 1):
            moment = datetime(year, month, int(day), hour_24, int(minute or 0), tzinfo=zone)
            if moment >= now - timedelta(days=1):
                return int(moment.timestamp())
    except ValueError:  # a bad month name, day, hour or minute
        return None
    return None


def _zone(name: str | None, now: datetime) -> tzinfo:
    """The named zone, else this PC's (no name, or it can't load even with tzdata)."""
    if name:
        with contextlib.suppress(KeyError, ValueError, OSError):  # not found / bad key
            return ZoneInfo(name.strip())
    return now.astimezone().tzinfo or now.tzinfo

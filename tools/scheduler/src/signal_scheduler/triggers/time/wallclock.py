"""Wall-clock helpers for the time trigger: parse "08:00" and "2026-12-20T08:00", turn a
local wall time into an aware time, and say a time in words ("8:00 AM")."""

from datetime import UTC, date, datetime, tzinfo

from signal_scheduler.checks import CLOCK_FORMAT

# The format items use for a local date and time (no zone: they follow the PC's zone).
LOCAL_DATETIME_FORMAT = "%Y-%m-%dT%H:%M"


def parse_clock(text: str) -> tuple[int, int]:
    """Parse "HH:MM" (24-hour) into (hour, minute).

    Raises:
        ValueError: It isn't a valid 24-hour time.
    """
    parsed = datetime.strptime(text, CLOCK_FORMAT)
    return parsed.hour, parsed.minute


def parse_local(text: str) -> datetime:
    """Parse "YYYY-MM-DDTHH:MM" into a naive local wall time.

    Raises:
        ValueError: It isn't in that form or isn't a real date.
    """
    return datetime.strptime(text, LOCAL_DATETIME_FORMAT)


def to_aware(wall: datetime, tz: tzinfo | None) -> datetime:
    """Turn a naive wall time into an aware one in `tz` (None: this PC's zone).

    A wall time that doesn't exist (inside a spring-forward gap) lands just after the
    gap, and one that happens twice (fall-back) means its first occurrence (fold=0).
    """
    if tz is None:
        # astimezone() on a naive time reads it as the OS's local time, DST included.
        return wall.astimezone()
    # The round trip through UTC moves a gap time to the real time it stands for.
    return wall.replace(tzinfo=tz).astimezone(UTC).astimezone(tz)


def as_utc(moment: datetime) -> datetime:
    """`moment` in UTC. Compare and add in UTC: Python compares and adds two times that
    share one tzinfo by wall clock, which is wrong across a DST change."""
    return moment.astimezone(UTC)


def local_date(moment: datetime, tz: tzinfo | None) -> date:
    """The local calendar date of an aware time in `tz` (None: this PC's zone)."""
    return moment.astimezone(tz).date()


def say_clock(hour: int, minute: int) -> str:
    """A time of day in words: (8, 0) -> "8:00 AM", (0, 30) -> "12:30 AM"."""
    suffix = "AM" if hour < 12 else "PM"
    return f"{(hour % 12) or 12}:{minute:02d} {suffix}"


def say_moment(moment: datetime) -> str:
    """A date and time in words: "Wed 16 Dec 2026, 8:00 AM"."""
    return f"{moment:%a} {moment.day} {moment:%b %Y}, {say_clock(moment.hour, moment.minute)}"

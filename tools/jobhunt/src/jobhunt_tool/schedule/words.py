"""Plain-words descriptions of the schedule and pause state. Pure: no clock, no files."""

from datetime import date

from jobhunt_tool.schedule.plan import clock_minutes, plan_times
from jobhunt_tool.settings import DAYS, PauseSettings, ScheduleSettings

# Under this many minutes apart, a run still going makes the next trigger skip.
MIN_GAP_MINUTES = 180
_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri")
_WEEKEND = ("sat", "sun")


def clock_words(hhmm: str) -> str:
    """'14:00' -> '2:00 PM'."""
    hour, minute = int(hhmm[:2]), hhmm[3:]
    return f"{hour % 12 or 12}:{minute} {'AM' if hour < 12 else 'PM'}"


def join_words(items: list[str]) -> str:
    """'a', 'a and b' or 'a, b and c'."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def days_words(days: tuple[str, ...], is_inside: bool = False) -> str:
    """'Every day', 'Weekdays', 'Weekends', or 'Mon, Wed and Fri'.

    `is_inside` a sentence a named group is lower-case; 'Mon, Wed' stays as is.
    """
    named = {DAYS: "Every day", _WEEKDAYS: "Weekdays", _WEEKEND: "Weekends"}.get(days)
    if named is None:
        return join_words([d.capitalize() for d in days])
    return named.lower() if is_inside else named


def schedule_words(schedule: ScheduleSettings) -> str:
    """Whole schedule in words, e.g. 'Every day at 9:00 AM, 2:00 PM and 8:00 PM'."""
    days = days_words(schedule.days)
    if schedule.mode == "times":
        return f"{days} at {join_words([clock_words(t) for t in schedule.times])}"
    return (
        f"Every {schedule.every_hours} hours from {clock_words(schedule.start)} "
        f"to {clock_words(schedule.end)}, {days_words(schedule.days, is_inside=True)}"
    )


def slot_words(schedule: ScheduleSettings, at: str) -> str:
    """One run time in words, e.g. 'Weekdays at 9:00 AM'."""
    return f"{days_words(schedule.days)} at {clock_words(at)}"


def pause_words(pause: PauseSettings, today: date) -> str | None:
    """None when runs aren't paused, else 'Paused' or 'Paused until Sat Dec 20'."""
    if pause.paused:
        return "Paused"
    until = pause.until_after(today)
    return f"Paused until {until:%a %b} {until.day}" if until else None


def gap_warnings(schedule: ScheduleSettings) -> list[str]:
    """At most one line, when two consecutive planned runs are under 3 hours apart."""
    minutes = [clock_minutes(t) for t in plan_times(schedule)]
    gaps = [b - a for a, b in zip(minutes, minutes[1:], strict=False)]
    # The wrap past midnight only counts when some allowed day is followed by another one.
    on = [d in schedule.days for d in DAYS]
    if any(on[i] and on[(i + 1) % 7] for i in range(7)):
        gaps.append(minutes[0] + 24 * 60 - minutes[-1])
    if any(gap < MIN_GAP_MINUTES for gap in gaps):
        return ["Some runs are under 3 hours apart: a run still going makes the next one skip."]
    return []

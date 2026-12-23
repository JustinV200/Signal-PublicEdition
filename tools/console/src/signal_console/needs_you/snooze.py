"""Snooze presets: the three times Home's Snooze offers, as real times."""

from datetime import datetime, timedelta

SNOOZE_PRESETS = ("hour", "morning", "week")
MORNING_HOUR = 8


def snooze_until(preset: str, now: datetime) -> datetime:
    """hour: now + 1 h; morning: the next 08:00 local strictly after now; week: now + 7 days.

    Raises:
        ValueError: `preset` isn't one of SNOOZE_PRESETS.
    """
    if preset == "hour":
        return now + timedelta(hours=1)
    if preset == "week":
        return now + timedelta(days=7)
    if preset != "morning":
        raise ValueError(f"preset must be one of {', '.join(SNOOZE_PRESETS)}")
    local = now.astimezone()
    morning = local.replace(hour=MORNING_HOUR, minute=0, second=0, microsecond=0)
    if morning <= local:
        morning += timedelta(days=1)
    # Re-read the zone after the add, so a DST change in between still lands on 08:00.
    return morning.replace(tzinfo=None).astimezone()

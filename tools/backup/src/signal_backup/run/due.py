"""When the nightly run is due: once after each `after_hour`, local time."""

from datetime import datetime, time, timedelta, tzinfo


def boundary(now: datetime, after_hour: int, zone: tzinfo | None = None) -> datetime:
    """The latest `after_hour` o'clock that has passed.

    Args:
        now: An aware time.
        zone: Whose clock; this PC's if None.
    """
    local = now.astimezone(zone)
    day = local.date() if local.hour >= after_hour else local.date() - timedelta(days=1)
    wall = datetime.combine(day, time(after_hour))
    # astimezone() on a naive time gives it the offset in force on that day.
    return wall.replace(tzinfo=zone) if zone else wall.astimezone()


def is_since(stamp: str | None, since: datetime, now: datetime) -> bool:
    """Whether the ISO time `stamp` is at or after `since` and not in the future."""
    if not stamp:
        return False
    try:
        return since <= datetime.fromisoformat(stamp) <= now
    except (TypeError, ValueError):
        return False  # not a time: as good as never


def is_due(status: dict, now: datetime, after_hour: int, zone: tzinfo | None = None) -> bool:
    """Whether neither a good nor a partial backup was made since the last boundary."""
    since = boundary(now, after_hour, zone)
    return not any(is_since(status.get(key), since, now) for key in _DONE_KEYS)


_DONE_KEYS = ("last_good_at", "last_partial_at")

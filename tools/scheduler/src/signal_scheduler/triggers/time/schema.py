"""validate_time: field errors for a time trigger's spec.

Shapes (every wall time is local, with no zone):
  {"kind": "time", "schedule": "once", "at": "2026-12-20T08:00"}
  {"kind": "time", "schedule": "every", "minutes": 30}   (or "hours": 2; optional "start")
  {"kind": "time", "schedule": "daily", "time": "08:00"}
  {"kind": "time", "schedule": "weekly", "days": ["mon", "fri"], "time": "08:00"}
  {"kind": "time", "schedule": "monthly", "day": 31, "time": "08:00"}
  {"kind": "time", "schedule": "cron", "cron": "0 8 * * 1-5"}
"""

from datetime import datetime

from signal_scheduler.checks import CheckContext, Errors, check_int, check_known_keys, is_clock
from signal_scheduler.triggers.time.cron import CronError, parse_cron
from signal_scheduler.triggers.time.cron_gaps import shortest_gap_minutes
from signal_scheduler.triggers.time.recurrence import HORIZON_DAYS, WEEKDAY_KEYS
from signal_scheduler.triggers.time.wallclock import as_utc, local_date, parse_local, to_aware

# The fields each schedule takes besides "kind" and "schedule".
SCHEDULE_FIELDS = {
    "once": {"at"},
    "every": {"minutes", "hours", "start"},
    "daily": {"time"},
    "weekly": {"days", "time"},
    "monthly": {"day", "time"},
    "cron": {"cron"},
}
MAX_INTERVAL_MINUTES = 7 * 24 * 60
MAX_CRON_CHARS = 120


def validate_time(spec: dict, ctx: CheckContext) -> Errors:
    """Check a time trigger.

    Returns:
        Field errors keyed relative to the trigger ("cron", "minutes"...); empty if valid.
    """
    schedule = spec.get("schedule")
    if schedule not in SCHEDULE_FIELDS:
        return {"schedule": f"Pick one of: {', '.join(SCHEDULE_FIELDS)}."}
    errors = check_known_keys(spec, SCHEDULE_FIELDS[schedule] | {"kind", "schedule"})
    checker = {
        "once": _check_once,
        "every": _check_every,
        "cron": _check_cron,
    }.get(schedule, _check_calendar)
    errors.update(checker(spec, ctx))
    return errors


def _check_once(spec: dict, ctx: CheckContext) -> Errors:
    at = _parse_local_field(spec.get("at"))
    if at is None:
        return {"at": "Give a date and time as YYYY-MM-DDTHH:MM, such as 2026-12-20T08:00."}
    if as_utc(to_aware(at, ctx.tz)) <= as_utc(ctx.now):
        return {"at": "That time has already passed."}
    return {}


def _check_every(spec: dict, ctx: CheckContext) -> Errors:
    errors: Errors = {}
    if ("minutes" in spec) == ("hours" in spec):
        return {"minutes": "Give either minutes or hours, not both or neither."}
    unit = "minutes" if "minutes" in spec else "hours"
    scale = 1 if unit == "minutes" else 60
    error = check_int(spec[unit], 1, MAX_INTERVAL_MINUTES // scale, what=unit)
    if error:
        errors[unit] = error
    elif spec[unit] * scale < ctx.settings.min_interval_minutes:
        errors[unit] = f"Repeat every {ctx.settings.min_interval_minutes} minutes or longer."
    if "start" in spec and _parse_local_field(spec["start"]) is None:
        errors["start"] = "Give a date and time as YYYY-MM-DDTHH:MM, such as 2026-12-20T08:00."
    return errors


def _check_calendar(spec: dict, ctx: CheckContext) -> Errors:
    errors: Errors = {}
    if not is_clock(spec.get("time")):
        errors["time"] = "Give a 24-hour time as HH:MM, such as 08:00."
    if spec["schedule"] == "weekly":
        days = spec.get("days")
        if not isinstance(days, list) or not days or any(d not in WEEKDAY_KEYS for d in days):
            errors["days"] = f"Pick one or more days from: {', '.join(WEEKDAY_KEYS)}."
    if spec["schedule"] == "monthly":
        error = check_int(spec.get("day"), 1, 31)
        if error:
            errors["day"] = error
    return errors


def _check_cron(spec: dict, ctx: CheckContext) -> Errors:
    text = spec.get("cron")
    if not isinstance(text, str) or not text.strip():
        return {"cron": "Give a cron expression, such as 0 8 * * 1-5."}
    if len(text) > MAX_CRON_CHARS:
        return {"cron": f"Keep it under {MAX_CRON_CHARS} characters."}
    try:
        cron = parse_cron(text)
    except CronError as error:
        return {"cron": str(error)}
    gap = shortest_gap_minutes(cron, local_date(ctx.now, ctx.tz), HORIZON_DAYS)
    if gap is None:
        return {"cron": "This never runs (no date matches it)."}
    shortest = ctx.settings.min_interval_minutes
    if gap < shortest:
        return {"cron": f"This runs more often than every {shortest} minutes."}
    return {}


def _parse_local_field(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return parse_local(value)
    except ValueError:
        return None

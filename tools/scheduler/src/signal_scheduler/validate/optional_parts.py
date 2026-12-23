"""Checks for an item's optional parts: its conditions and its limits.

conditions: {"between": {"from": "22:00", "to": "07:00"}, "only_when_away": true,
             "only_when_not_sleeping": true}
limits: {"max_runs_per_hour": 4, "end_date": "2027-01-31", "max_runs": 10,
         "pause_during_sleep": true, "pause_during_away": false}
"""

from datetime import date

from signal_scheduler.checks import (
    CheckContext,
    Errors,
    check_bool,
    check_int,
    check_known_keys,
    is_clock,
)

CONDITION_FLAGS = {"only_when_away", "only_when_not_sleeping"}
LIMIT_FLAGS = {"pause_during_sleep", "pause_during_away"}
MAX_TOTAL_RUNS = 100_000
CLOCK_HINT = "Give a 24-hour time as HH:MM, such as 08:00."


def check_conditions(conditions: object) -> Errors:
    """Field errors for an item's conditions, keyed "conditions.<field>"."""
    if not isinstance(conditions, dict):
        return {"conditions": "This must be an object of conditions."}
    errors = check_known_keys(conditions, CONDITION_FLAGS | {"between"}, "conditions.")
    for flag in CONDITION_FLAGS & conditions.keys():
        error = check_bool(conditions[flag])
        if error:
            errors[f"conditions.{flag}"] = error
    if "between" in conditions:
        errors.update(_check_between(conditions["between"]))
    return errors


def check_limits(limits: object, ctx: CheckContext) -> Errors:
    """Field errors for an item's limits, keyed "limits.<field>"."""
    if not isinstance(limits, dict):
        return {"limits": "This must be an object of limits."}
    errors = check_known_keys(
        limits, LIMIT_FLAGS | {"max_runs_per_hour", "end_date", "max_runs"}, "limits."
    )
    found = {
        "max_runs_per_hour": lambda v: check_int(
            v, 1, ctx.settings.global_runs_per_hour, what="runs an hour"
        ),
        "max_runs": lambda v: check_int(v, 1, MAX_TOTAL_RUNS, what="runs"),
        "end_date": lambda v: _check_end_date(v, ctx),
        **{flag: check_bool for flag in LIMIT_FLAGS},
    }
    for field, check in found.items():
        if field in limits:
            error = check(limits[field])
            if error:
                errors[f"limits.{field}"] = error
    return errors


def _check_between(between: object) -> Errors:
    if not isinstance(between, dict) or set(between) != {"from", "to"}:
        return {"conditions.between": 'Give "from" and "to" times, such as 08:00 and 22:00.'}
    errors: Errors = {}
    for end in ("from", "to"):
        if not is_clock(between[end]):
            errors[f"conditions.between.{end}"] = CLOCK_HINT
    if not errors and between["from"] == between["to"]:
        errors["conditions.between"] = "The start and end times must differ."
    return errors


def _check_end_date(value: object, ctx: CheckContext) -> str | None:
    try:
        end = date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        end = None
    if end is None:
        return "Give a date as YYYY-MM-DD, such as 2027-01-31."
    if end < ctx.now.astimezone(ctx.tz).date():
        return "That date has already passed."
    return None

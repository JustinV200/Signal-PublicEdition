"""How an event trigger is checked: subscribed ("Arrives as it happens") or polled every N minutes.

A kind's `checked(spec)` returns SUBSCRIBED or poll_every(spec); the page and `preview` show
it, and the daemon polls a polled kind on that beat. Polled kinds share the optional
`every_minutes` field (EVERY_FIELD) and its check, so every one reads the same.
"""

from signal_scheduler.checks import CheckContext, Errors, check_int

SUBSCRIBED = {"method": "subscribe"}
EVERY_FIELD = "every_minutes"
DEFAULT_EVERY_MINUTES = 10
MAX_EVERY_MINUTES = 24 * 60


def poll_every(spec: dict) -> dict:
    """{"method": "poll", "minutes": N} for a valid polled spec (N defaults to 10)."""
    return {"method": "poll", "minutes": spec.get(EVERY_FIELD, DEFAULT_EVERY_MINUTES)}


def check_every(spec: dict, ctx: CheckContext) -> Errors:
    """The `every_minutes` field's error, if any: a whole number from the shortest repeat
    (config's min_interval_minutes, 5) up to a day."""
    if EVERY_FIELD not in spec:
        return {}
    shortest = ctx.settings.min_interval_minutes
    error = check_int(spec[EVERY_FIELD], shortest, MAX_EVERY_MINUTES, what="minutes")
    return {EVERY_FIELD: error} if error else {}


def checked_words(checked: dict) -> str:
    """The method in words: "Arrives as it happens" or "Checked every 10 minutes"."""
    if checked.get("method") == "poll":
        minutes = checked["minutes"]
        return f"Checked every {minutes} minute{'' if minutes == 1 else 's'}"
    return "Arrives as it happens"

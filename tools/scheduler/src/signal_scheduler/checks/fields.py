"""Small field checks: text length, whole-number ranges, yes/no values and unknown keys.

Each returns the error words for one field, or None when the value is fine. Callers put
the words under the field's name in an `Errors` map.
"""

from datetime import datetime
from typing import Any

# field name -> what's wrong with it, in words
Errors = dict[str, str]
# A time of day in items: 24-hour, such as "08:00".
CLOCK_FORMAT = "%H:%M"


def check_text(value: Any, max_chars: int, *, required: bool = True) -> str | None:
    """Check a text field is a string within `max_chars` (and not blank when required).

    Returns:
        The error words, or None when the value is fine.
    """
    if value is None or value == "":
        return "Fill this in." if required else None
    if not isinstance(value, str):
        return "This must be text."
    if required and not value.strip():
        return "Fill this in."
    if len(value) > max_chars:
        return f"Keep it under {max_chars:,} characters (this one has {len(value):,})."
    return None


def check_int(value: Any, low: int, high: int, *, what: str = "") -> str | None:
    """Check a value is a whole number from `low` to `high`.

    Args:
        what: The unit to name in the error ("minutes"), if any.

    Returns:
        The error words, or None when the value is fine.
    """
    unit = f" {what}" if what else ""
    # bool is an int subclass in Python; true and false aren't numbers here.
    if isinstance(value, bool) or not isinstance(value, int):
        return f"This must be a whole number{unit}."
    if value < low:
        return f"Use at least {low:,}{unit}."
    if value > high:
        return f"Use at most {high:,}{unit}."
    return None


def check_bool(value: Any) -> str | None:
    """Check a value is true or false.

    Returns:
        The error words, or None when the value is fine.
    """
    return None if isinstance(value, bool) else "This must be true or false."


def is_clock(value: Any) -> bool:
    """True if `value` is a 24-hour "HH:MM" time of day."""
    if not isinstance(value, str):
        return False
    try:
        datetime.strptime(value, CLOCK_FORMAT)
    except ValueError:
        return False
    return True


def check_known_keys(value: dict, allowed: set[str], prefix: str = "") -> dict[str, str]:
    """Flag every key of `value` that isn't in `allowed`.

    Returns:
        An error per unknown key, keyed `prefix + key`.
    """
    return {prefix + key: "This isn't a field here." for key in value if key not in allowed}

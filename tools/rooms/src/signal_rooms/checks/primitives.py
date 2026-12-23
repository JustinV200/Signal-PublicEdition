"""Small value checks every rooms parser shares (hex, ints, control chars, canonical base64).

Stdlib only. `checks/fields.py` builds field validators on top of these.
"""

import base64
import unicodedata

# Largest int every JSON reader keeps exact (2**53 - 1).
MAX_SAFE_INT = 2**53 - 1
_HEX_DIGITS = frozenset("0123456789abcdef")


class CheckError(ValueError):
    """A value failed a check. The message is in words and starts with the field path."""


def is_hex(value: object, length: int = 64) -> bool:
    """True for a lowercase hex str of exactly `length` characters (uppercase is refused)."""
    return isinstance(value, str) and len(value) == length and set(value) <= _HEX_DIGITS


def is_int(value: object, low: int = 0, high: int = MAX_SAFE_INT) -> bool:
    """True for an int (never a bool) with low <= value <= high."""
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def has_control_chars(text: str) -> bool:
    """True when any character is a control (Cc) or format (Cf) character, e.g. newline, RLO."""
    return any(unicodedata.category(char) in ("Cc", "Cf") for char in text)


def decode_b64(value: object) -> bytes:
    """Decode canonical base64 text to bytes.

    Refuses missing padding and non-zero trailing bits, so one byte string (a signature, say)
    has exactly one text form.

    Raises:
        CheckError: not a str, not valid base64, or not the canonical form.
    """
    if not isinstance(value, str):
        raise CheckError("isn't canonical base64")
    try:
        raw = base64.b64decode(value, validate=True)
    except ValueError as error:
        raise CheckError("isn't canonical base64") from error
    if base64.b64encode(raw).decode() != value:
        raise CheckError("isn't canonical base64")
    return raw

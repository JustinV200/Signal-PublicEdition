"""Canonical JSON bytes: the one text form that gets signed and hashed.

Part of signing/. Anything that could have two encodings (floats, tuples, huge ints) is refused.
"""

import json

from signal_rooms.checks import MAX_SAFE_INT

# Deepest nesting a signed value may have (stops stack-heavy input).
MAX_DEPTH = 32


class RecordError(ValueError):
    """A record or value was refused. The message is in words."""


def _check_tree(value: object, depth: int) -> None:
    """Raise RecordError unless `value` is only JSON-safe types (see canonical_bytes)."""
    if depth > MAX_DEPTH:
        raise RecordError(f"value is nested deeper than {MAX_DEPTH} levels")
    if value is None or isinstance(value, (str, bool)):
        return
    if isinstance(value, int):
        if abs(value) > MAX_SAFE_INT:
            raise RecordError("number is too large to sign exactly")
    elif isinstance(value, list):
        for item in value:
            _check_tree(item, depth + 1)
    elif isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise RecordError("object keys must be text")
            _check_tree(item, depth + 1)
    else:
        raise RecordError(f"can't sign a {type(value).__name__}")


def canonical_bytes(value: object) -> bytes:
    """The canonical UTF-8 JSON of `value`: sorted keys, no spaces, no ASCII escaping.

    Raises:
        RecordError: floats, tuples, bytes, non-text keys, ints beyond +-(2**53-1), nesting past
            32 levels, or text with a lone surrogate.
    """
    _check_tree(value, 1)
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError as error:
        raise RecordError("text has an invalid character") from error

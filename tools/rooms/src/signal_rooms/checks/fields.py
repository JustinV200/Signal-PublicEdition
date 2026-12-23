"""Field validators built from the primitives; rooms wire and log schemas are made of these.

A `Check` takes any value and returns None when fine, else the problem in words.
"""

import re
from collections.abc import Callable, Mapping
from typing import cast

from signal_rooms.checks.primitives import (
    MAX_SAFE_INT,
    CheckError,
    decode_b64,
    has_control_chars,
    is_hex,
    is_int,
)

Check = Callable[[object], str | None]


def hex_field(length: int = 64) -> Check:
    """A lowercase hex string of exactly `length` characters."""

    def check(value: object) -> str | None:
        return None if is_hex(value, length) else f"must be {length} lowercase hex characters"

    return check


def int_field(low: int = 0, high: int = MAX_SAFE_INT) -> Check:
    """An integer (not a bool) from `low` to `high`."""

    def check(value: object) -> str | None:
        return None if is_int(value, low, high) else f"must be a whole number from {low} to {high}"

    return check


def bool_field() -> Check:
    """Exactly True or False."""

    def check(value: object) -> str | None:
        return None if isinstance(value, bool) else "must be true or false"

    return check


def text_field(max_chars: int, pattern: str | None = None) -> Check:
    """Text of 1..max_chars, no control/format chars, no outer spaces, matching `pattern`."""
    compiled = re.compile(pattern) if pattern else None

    def check(value: object) -> str | None:
        if not isinstance(value, str):
            return "must be text"
        if not 1 <= len(value) <= max_chars:
            return f"must be 1 to {max_chars} characters"
        if has_control_chars(value):
            return "has control characters"
        if value != value.strip():
            return "has spaces at the start or end"
        if compiled and not compiled.fullmatch(value):
            return "has the wrong shape"
        return None

    return check


def one_of(*values: object) -> Check:
    """Exactly one of `values` (same type and equal, so True never matches 1)."""

    def check(value: object) -> str | None:
        if any(type(v) is type(value) and v == value for v in values):
            return None
        return "isn't an allowed value"

    return check


def nullable(check: Check) -> Check:
    """None passes; anything else goes through `check`."""

    def wrapped(value: object) -> str | None:
        return None if value is None else check(value)

    return wrapped


def list_field(item: Check, max_items: int, min_items: int = 0, unique: bool = False) -> Check:
    """A list of `min_items`..`max_items` items that each pass `item` (unique: no repeats)."""

    def check(value: object) -> str | None:
        if not isinstance(value, list):
            return "must be a list"
        if not min_items <= len(value) <= max_items:
            return f"must have {min_items} to {max_items} items"
        for index, entry in enumerate(value):
            problem = item(entry)
            if problem:
                return f"[{index}]: {problem}"
        if unique and any(entry in value[:i] for i, entry in enumerate(value)):
            return "has repeated items"
        return None

    return check


def b64_field(max_bytes: int, exact_bytes: int | None = None) -> Check:
    """Canonical base64 that decodes to at most `max_bytes` (or exactly `exact_bytes`)."""

    def check(value: object) -> str | None:
        try:
            raw = decode_b64(value)
        except CheckError as error:
            return str(error)
        if exact_bytes is not None and len(raw) != exact_bytes:
            return f"must decode to exactly {exact_bytes} bytes"
        return None if len(raw) <= max_bytes else f"must decode to at most {max_bytes} bytes"

    return check


def any_object() -> Check:
    """A dict with str keys; whoever uses it checks the contents."""

    def check(value: object) -> str | None:
        ok = isinstance(value, dict) and all(isinstance(key, str) for key in value)
        return None if ok else "must be an object"

    return check


def object_field(
    required: Mapping[str, Check], optional: Mapping[str, Check] | None = None
) -> Check:
    """An object with exactly the required keys plus any of the optional ones, each checked."""
    optional = optional or {}

    def check(value: object) -> str | None:
        if not isinstance(value, dict):
            return "must be an object"
        for name in required:
            if name not in value:
                return f"{name}: missing"
        for name in value:
            if name not in required and name not in optional:
                return f"{name}: not an allowed field"
        for name, field in {**required, **optional}.items():
            if name in value and (problem := field(value[name])):
                return f"{name}: {problem}"
        return None

    return check


def check_object(
    value: object,
    required: Mapping[str, Check],
    optional: Mapping[str, Check] | None = None,
    what: str = "body",
) -> dict:
    """Check `value` against the schema and return it.

    Raises:
        CheckError: "<what>: <problem>" naming the first bad field.
    """
    problem = object_field(required, optional)(value)
    if problem:
        raise CheckError(f"{what}: {problem}")
    return cast(dict, value)

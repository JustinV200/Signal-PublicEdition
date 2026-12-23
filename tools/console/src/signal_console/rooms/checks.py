"""Checks for a request body's fields. Every failure is a 400 `bad_request` naming the field."""

from collections.abc import Collection, Mapping
from typing import Any

from signal_console.rooms.errors import bad_request
from signal_console.rooms.ids import is_hex


def hex_field(body: Mapping[str, Any], name: str, length: int = 64) -> str:
    """`body[name]` as `length` lowercase hex characters (RoomsError otherwise)."""
    value = body.get(name)
    if not is_hex(value, length):
        raise bad_request(f"{name} must be {length} lowercase hex characters")
    return value


def text_field(body: Mapping[str, Any], name: str, max_chars: int, *, min_chars: int = 1) -> str:
    """`body[name]` as a string of `min_chars` to `max_chars` characters, untrimmed."""
    value = body.get(name)
    if not isinstance(value, str) or not min_chars <= len(value) <= max_chars:
        raise bad_request(f"{name} must be text of {min_chars} to {max_chars} characters")
    return value


def flag_field(body: Mapping[str, Any], name: str) -> bool:
    """`body[name]` as a real boolean (RoomsError for anything else, 0 and 1 included)."""
    value = body.get(name)
    if not isinstance(value, bool):
        raise bad_request(f"{name} must be true or false")
    return value


def int_field(body: Mapping[str, Any], name: str, low: int, high: int) -> int:
    """`body[name]` as a whole number from `low` to `high` (a boolean isn't one)."""
    value = body.get(name)
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise bad_request(f"{name} must be a whole number from {low} to {high}")
    return value


def choice_field(body: Mapping[str, Any], name: str, choices: Collection[str]) -> str:
    """`body[name]` as one of `choices`."""
    value = body.get(name)
    # The type check comes first: a list or object can't be looked up in a set.
    if not isinstance(value, str) or value not in choices:
        raise bad_request(f"{name} must be one of: {', '.join(sorted(choices))}")
    return value


def list_field(
    body: Mapping[str, Any], name: str, choices: Collection[str] | None, max_items: int
) -> list[str]:
    """`body[name]` as up to `max_items` different strings, each in `choices` (None: any text)."""
    value = body.get(name)
    if (
        not isinstance(value, list)
        or len(value) > max_items
        or not all(isinstance(item, str) for item in value)
        or len(set(value)) != len(value)
    ):
        raise bad_request(f"{name} must be a list of at most {max_items} different strings")
    if choices is not None and any(item not in choices for item in value):
        raise bad_request(f"{name} may hold only: {', '.join(sorted(choices))}")
    return value


def only_fields(body: Mapping[str, Any], allowed: Collection[str]) -> None:
    """Refuse a body with a key outside `allowed` (RoomsError)."""
    # The unknown key isn't echoed: it is the caller's text.
    if any(key not in allowed for key in body):
        raise bad_request(f"the body may hold only: {', '.join(sorted(allowed)) or 'nothing'}")

"""The value checks of the action rows: each is `take(body, name)`, raising `bad_request`.

Part of rooms/actions. They check type and length and never trim, clean or shorten: what the
page sends is what the daemon gets (Amendment 7).
"""

from collections.abc import Collection, Mapping
from functools import partial
from pathlib import PurePath
from typing import Any

from signal_console.rooms import bad_request, choice_field, hex_field, text_field

MAX_MESSAGE_BYTES = 16 * 1024
MAX_PATH_CHARS = 1000
MAX_PATTERNS, MAX_PATTERN_CHARS = 256, 200  # the daemon's limits for a sharing rule

id_value = hex_field  # 64 hex: a member, invite, request, ask or digest
repo_value = partial(hex_field, length=16)


def text_of(max_chars: int) -> Any:
    """Text of 1 to `max_chars` characters."""
    return partial(text_field, max_chars=max_chars)


def choice_of(choices: Collection[str]) -> Any:
    """One of `choices`."""
    return partial(choice_field, choices=choices)


def number_of(choices: Collection[int]) -> Any:
    """One of these whole numbers."""

    def take(body: Mapping[str, Any], name: str) -> int:
        value = body.get(name)
        if type(value) is not int or value not in choices:
            raise bad_request(f"{name} must be one of: {', '.join(map(str, sorted(choices)))}")
        return value

    return take


def message_value(body: Mapping[str, Any], name: str) -> str:
    """A chat message or ask: 1 to 16 KiB of UTF-8."""
    value = body.get(name)
    try:
        size = len(value.encode("utf-8")) if isinstance(value, str) else 0
    except UnicodeEncodeError:  # half of a surrogate pair
        size = 0
    if not 0 < size <= MAX_MESSAGE_BYTES:
        raise bad_request(f"{name} must be text of 1 to {MAX_MESSAGE_BYTES} bytes")
    return value


def absolute_path(body: Mapping[str, Any], name: str) -> str:
    """A full path on this PC."""
    value = text_field(body, name, MAX_PATH_CHARS)
    if "\0" in value or not PurePath(value).is_absolute():
        raise bad_request(f"{name} must be a full path")
    return value


def patterns(body: Mapping[str, Any], name: str) -> list[str]:
    """A repo's sharing patterns."""
    value = body.get(name)
    if (
        not isinstance(value, list)
        or len(value) > MAX_PATTERNS
        or not all(isinstance(item, str) and 0 < len(item) <= MAX_PATTERN_CHARS for item in value)
    ):
        raise bad_request(f"{name} must be a list of at most {MAX_PATTERNS} patterns")
    return value


def patterns_or_every(body: Mapping[str, Any], name: str) -> list[str] | None:
    """`patterns`, or null for every branch or folder. It must be there either way."""
    if name in body and body[name] is None:
        return None
    return patterns(body, name)

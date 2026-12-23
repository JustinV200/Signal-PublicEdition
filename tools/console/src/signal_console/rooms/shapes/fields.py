"""Readers for single values in a daemon reply: none of them raises, whatever the value is.

Names for people are cleaned (`line`); names for machines are not (`exact`): a path or pattern
the page sends back arrives as the daemon has it, or not at all.

Part of rooms/shapes. Every other module here reads the daemon's JSON through these, because
much of it is chosen by other members.
"""

from collections.abc import Collection
from datetime import UTC, datetime
from typing import Any

from signal_confirm import sanitize_text

from signal_console.actions import is_invisible
from signal_console.rooms.ids import is_hex
from signal_console.rooms.local_paths import holds_local_path

NAME_CHARS = 64  # names, room names, labels, model names
TEXT_CHARS = 300  # the daemon's own words and other one-line texts
# The payer's text names every machine it runs on or skips: up to 256 of each, a name and a
# short key per machine. A cut would block the join.
PAYER_CHARS = 50_000
PATH_CHARS = 400  # a path inside a room (the daemon's limit)
LOCAL_PATH_CHARS = 4096  # a path on this PC
PATTERN_CHARS = 200  # a sharing rule
BRAILLE_BLANK = "\u2800"
MODES = ("full_trust", "secure", "read_only_agent", "chat_only")
ID_LENGTH = 64  # room, member key, entry, item, digest
REPO_ID_LENGTH = 16
SHARE_ID_LENGTH = 32


def iso(seconds: object) -> str:
    """Unix `seconds` as ISO UTC text with milliseconds, as events.now_iso writes it.

    A value that isn't a number or is out of range becomes the epoch: members choose their
    own times, and a bad one mustn't cost the row.
    """
    if isinstance(seconds, int | float) and not isinstance(seconds, bool):
        try:
            return datetime.fromtimestamp(seconds, UTC).isoformat(timespec="milliseconds")
        except (OverflowError, OSError, ValueError):
            pass  # too big, before 1970 on Windows, or NaN
    return datetime.fromtimestamp(0, UTC).isoformat(timespec="milliseconds")


def iso_or_none(seconds: object) -> str | None:
    """`iso(seconds)`, or None when there is no time."""
    return None if seconds is None else iso(seconds)


def line(value: object, limit: int = TEXT_CHARS) -> str:
    """`value` as one clean line of at most `limit` characters; "" when it isn't text."""
    return sanitize_text(value, limit) if isinstance(value, str) else ""


def text_or_none(value: object, limit: int = TEXT_CHARS) -> str | None:
    """`line(value)`, or None when nothing is left."""
    return line(value, limit) or None


def page_words(value: object, instead: str) -> str | None:
    """`text_or_none`, but `instead` when the text shows a file of this PC."""
    return instead if holds_local_path(value) else text_or_none(value)


def lines(value: object, limit: int = TEXT_CHARS) -> list[str]:
    """The texts of a list, each as one clean line; anything else in it is left out."""
    if not isinstance(value, list):
        return []
    return [cleaned for item in value if (cleaned := line(item, limit))]


def lines_or_none(value: object, limit: int = TEXT_CHARS) -> list[str] | None:
    """`lines(value)`, or None when there is no list."""
    return lines(value, limit) if isinstance(value, list) else None


def number(value: object) -> int | None:
    """A whole number of 0 or more, else None."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def count(value: object) -> int:
    """`number(value)`, with 0 for none."""
    return number(value) or 0


def is_on(value: object) -> bool:
    """Only a real `true` is on."""
    return value is True


def flag_or_none(value: object) -> bool | None:
    """A real bool, else None."""
    return value if isinstance(value, bool) else None


def obj(value: object) -> dict[str, Any]:
    """`value` when it is an object, else an empty one."""
    return value if isinstance(value, dict) else {}


def rows(value: object) -> list[dict[str, Any]]:
    """The objects of a list; [] when it isn't a list."""
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def kept(value: object, build: Any, *args: Any) -> list[Any]:
    """`build(row, *args)` for each row, without the rows it refused (None)."""
    return [built for row in rows(value) if (built := build(row, *args)) is not None]


def one_of(value: object, known: Collection[str], default: Any) -> Any:
    """`value` when it is one of the `known` texts, else `default`."""
    return value if isinstance(value, str) and value in known else default


def hex_or_none(value: object, length: int = ID_LENGTH) -> str | None:
    """`value` when it is an id of `length` hex characters, else None."""
    return value if is_hex(value, length) else None


def exact(value: object, limit: int) -> str | None:
    """`value` unchanged when it is text of 1 to `limit` characters, else None."""
    return value if isinstance(value, str) and 0 < len(value) <= limit else None


def exact_list(value: object, limit: int) -> list[str] | None:
    """The list unchanged, or None when it isn't a list or any item fails `exact`."""
    if isinstance(value, list) and all(exact(item, limit) is not None for item in value):
        return list(value)
    return None


def strings(value: object) -> list[str]:
    """The text items of a list, unchanged."""
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def mode_of(value: object) -> str | None:
    """A room mode; None when missing, and the least trusted one when unknown."""
    return None if value is None else one_of(value, MODES, "chat_only")


def is_shown(value: object) -> bool:
    """Text that still says something once cleaned, as the page's `plainName` judges it."""
    if not isinstance(value, str):
        return False
    cleaned = line(value, max(len(value), 1))
    return any(char not in (" ", BRAILLE_BLANK) and not is_invisible(char) for char in cleaned)

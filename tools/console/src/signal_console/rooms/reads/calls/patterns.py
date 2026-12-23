"""The small checks the table of whole replies is made of (see whole.py and fits.py).

Part of rooms/reads/calls.
"""

from typing import Any

from signal_console.rooms import is_hex
from signal_console.rooms.shapes import code_work, is_withdrawn, iso

ID_CHARS = 64
REPO_ID_CHARS = 16
TIME = (int, float, None)
TEXT = (str, None)


def is_id(value: Any) -> bool:
    return is_hex(value, ID_CHARS)


def is_repo(value: Any) -> bool:
    return is_hex(value, REPO_ID_CHARS)


def one_of_these(*choices: str) -> Any:
    return lambda value: isinstance(value, str) and value in choices


def is_count(value: Any) -> bool:
    return type(value) is int and value >= 0


def is_time(value: Any) -> bool:
    """Unix seconds that show as a time; `iso` turns any other value into the epoch."""
    return iso(value) != iso(None)


def is_text(value: Any) -> bool:
    return isinstance(value, str) and value != ""


def are_flags(value: Any) -> bool:
    """An object of booleans; which ones is the daemon's to say."""
    return isinstance(value, dict) and all(type(flag) is bool for flag in value.values())


def has_tries(code: Any) -> bool:
    """A join code held open here says how many wrong tries it has had."""
    is_open = isinstance(code, dict) and code.get("open_here") is True
    return not is_open or is_count(code.get("failed"))


def keeps(build: Any, *args: Any) -> Any:
    """A row pattern from a reader in `rooms.shapes` that takes a whole list and leaves out the
    rows it can't use."""
    return lambda row: len(build([row], *args)) == 1


def keeps_work(name: str) -> Any:
    return keeps(lambda rows: code_work({name: rows}, {})[name])


def is_waiting_entry(row: Any) -> bool:
    """The daemon sends these too; they aren't part of the history yet."""
    return isinstance(row, dict) and row.get("state") == "waiting"


def is_plain_or_blank(event: Any) -> bool:
    """A feed event whose `withdrawn`, when it's odd, comes with no text to lose."""
    data = event.get("data") if isinstance(event, dict) else None
    if not isinstance(data, dict):
        return True  # the event's own pattern refuses it
    return is_withdrawn(event) or isinstance(data.get("withdrawn", False), bool)


def is_unread(rooms: Any) -> bool:
    """Counts by room; a room that isn't there has nothing unread."""
    kinds = ("chat", "agent", "mentions", "events")
    return isinstance(rooms, dict) and all(
        isinstance(counts, dict) and all(is_count(counts.get(kind)) for kind in kinds)
        for counts in rooms.values()
    )

"""Whether a daemon reply holds what a pattern asks for, and if not, where it doesn't.

Part of rooms/reads/calls. The patterns are in `whole.py`.
"""

from collections.abc import Collection
from typing import Any


def misfit(value: Any, pattern: Any, at: str = "reply") -> str | None:
    """Where `value` doesn't fit `pattern`, or None when it does.

    A pattern is one of:
    - a dict: an object with at least these keys, each fitting its own pattern;
    - a list: a list whose every item fits every pattern in it;
    - a tuple: any one of its patterns fits;
    - a type: exactly that type, so True is no int;
    - a function: it doesn't answer None or False. The readers in `rooms.shapes` answer None
      for a row they can't use, so each is a pattern;
    - anything else: that value.

    The place is made of our own key names and list positions, so it's safe to log.
    """
    if isinstance(pattern, dict):
        if not isinstance(value, dict):
            return at
        # A missing key is reported even where null would do: null is an answer, missing isn't.
        missing = next((f"{at}.{key}" for key in pattern if key not in value), None)
        places = (misfit(value[key], pattern[key], f"{at}.{key}") for key in pattern)
        return missing or next(filter(None, places), None)
    if isinstance(pattern, list):
        if not isinstance(value, list):
            return at
        places = (misfit(v, p, f"{at}[{i}]") for i, v in enumerate(value) for p in pattern)
        return next(filter(None, places), None)
    if isinstance(pattern, tuple):
        return None if any(misfit(value, choice) is None for choice in pattern) else at
    if isinstance(pattern, type):
        return None if type(value) is pattern else at
    if callable(pattern):
        return at if pattern(value) in (None, False) else None
    return None if type(value) is type(pattern) and value == pattern else at


def sift(
    reply: dict[str, Any], pattern: dict[str, Any], keys: Collection[str], limit: int | None
) -> tuple[dict[str, Any], bool]:
    """`reply` with only the rows that fit in the lists at `keys`, and whether that is all.

    It isn't when a row was left out, or when the page was cut (`more`) or as long as the
    `limit` asked for: then others may have been pushed out.
    """
    lists = {key: reply[key] for key in keys if isinstance(reply.get(key), list)}
    good = {
        key: [row for row in found if misfit([row], pattern[key]) is None]
        for key, found in lists.items()
    }
    is_all = reply.get("more") is not True and all(
        len(good[key]) == len(found) and (limit is None or len(found) < limit)
        for key, found in lists.items()
    )
    return {**reply, **good}, is_all

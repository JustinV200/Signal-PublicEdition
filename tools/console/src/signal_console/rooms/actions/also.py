"""The daemon's `also` lines: what an admin write changed besides what was asked (Amendment 32).

Part of rooms/actions.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.rooms.shapes import TEXT_CHARS, line

MAX_LINES = 50


def also_of(path: str, raw: Mapping[str, Any]) -> dict[str, Any]:
    """What the reply of a write to `path` gains.

    Returns:
        {} unless `path` is an /admin/ write; else `{"also": lines}`, or `{"also": None}` when
        the daemon's list is missing or any of it is odd. Nothing is cut or dropped, so null
        never reads as "nothing else changed".
    """
    if not path.startswith("/admin/"):
        return {}
    lines = raw.get("also")
    is_whole = (
        isinstance(lines, list)
        and len(lines) <= MAX_LINES
        and all(isinstance(text, str) and text and line(text, TEXT_CHARS) == text for text in lines)
    )
    return {"also": list(lines) if is_whole else None}

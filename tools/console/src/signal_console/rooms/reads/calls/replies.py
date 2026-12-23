"""Small readers of whole daemon replies that more than one read uses.

Part of rooms/reads/calls. Each takes None for an extra without a reply and gives the field's
empty value then.
"""

from typing import Any

from signal_console.rooms.shapes import kept, mode_of, presence_rows
from signal_console.rooms.shapes import rows as objects


def rows(reply: dict[str, Any] | None, key: str) -> list[dict[str, Any]]:
    """The objects of the list at `reply[key]`; [] without a reply."""
    return objects((reply or {}).get(key))


def shaped(reply: dict[str, Any] | None, key: str, build: Any, *args: Any) -> list[Any]:
    """`build(row, *args)` for each row at `reply[key]`; [] without a reply."""
    return kept((reply or {}).get(key), build, *args)


def shaped_or_none(reply: dict[str, Any] | None, key: str, build: Any) -> list[Any] | None:
    """`shaped`, for a field that is null when it couldn't be checked."""
    return None if reply is None else shaped(reply, key, build)


def count_or_none(reply: dict[str, Any] | None, key: str) -> int | None:
    """How many rows `reply[key]` has; None without a reply."""
    return None if reply is None else len(rows(reply, key))


def full_auto(access: dict[str, Any] | None) -> bool | None:
    """Room full auto from an /agent/access reply."""
    return None if access is None else access["room_full_auto"]


def online_count(presence: dict[str, Any] | None) -> int | None:
    """How many members /presence/view shows online, you included."""
    if presence is None:
        return None
    return sum(row["online"] for row in presence_rows(presence.get("members")))


def room_mode(view: dict[str, Any] | None) -> str | None:
    """The room's own mode from an /admin/view reply."""
    return mode_of((view or {}).get("mode"))


def sync_row(status: dict[str, Any] | None, room: str) -> dict[str, Any] | None:
    """This room's row of a /sync/status reply, or None."""
    return next((row for row in rows(status, "rooms") if row.get("room") == room), None)

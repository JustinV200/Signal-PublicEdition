"""A direct message and a request for one, from /dm/list, as the page's JSON.

Part of rooms/shapes/room. The other person chose their own name, so a row is never built
without their key.
"""

from typing import Any

from signal_console.rooms.shapes.fields import (
    LOCAL_PATH_CHARS,
    NAME_CHARS,
    exact,
    flag_or_none,
    hex_or_none,
    is_on,
    iso,
    iso_or_none,
    line,
    obj,
    one_of,
    rows,
)
from signal_console.rooms.shapes.people import person

STATES = ("waiting", "open", "ended")


def _other(raw: dict) -> dict[str, Any] | None:
    """The other person: `person` is their key, the name and fingerprint sit beside it."""
    who = {"key": raw.get("person"), "name": raw.get("name")}
    return person({**who, "fingerprint": raw.get("fingerprint")}, with_role=False)


def dm_row(raw: object, presence: object = None) -> dict[str, Any] | None:
    """DmRow from a /dm/list row, or None without its room or person.

    `presence` is this message's /presence/view reply. `online` and `lastSeen` are None when
    it can't be read, and unless the message is open (nobody else is there to see).
    """
    source = obj(raw)
    room, who = hex_or_none(source.get("room")), _other(source)
    if room is None or who is None:
        return None
    state = one_of(source.get("state"), STATES, "unknown")
    seen: dict = {}
    if state == "open":
        members = rows(obj(presence).get("members"))
        seen = next((row for row in members if row.get("key") == who["key"]), {})
    older = source.get("older")
    return {
        "id": room,
        "person": who,
        "state": state,
        "online": flag_or_none(seen.get("online")),
        "lastSeen": iso_or_none(seen.get("last_seen")),
        "unread": None,  # the daemon counts nothing for a direct message
        "folder": is_on(source.get("folder")),
        "you": is_on(source.get("you")),
        "them": is_on(source.get("them")),
        "filesFolder": exact(source.get("files_folder"), LOCAL_PATH_CHARS),
        "blocked": is_on(source.get("blocked")),
        "older": [each for each in older if hex_or_none(each)] if isinstance(older, list) else [],
    }


def dm_request(raw: object) -> dict[str, Any] | None:
    """DmRequest: someone asking to message you, from a room you share; None without both."""
    source = obj(raw)
    via = obj(source.get("room"))
    who, room = _other(source), hex_or_none(via.get("id"))
    if who is None or room is None:
        return None
    name = line(via.get("name"), NAME_CHARS)
    return {"person": who, "room": {"id": room, "name": name}, "at": iso(source.get("at"))}

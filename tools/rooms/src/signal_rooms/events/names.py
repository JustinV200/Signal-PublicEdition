"""Display names for events: the room's name and what members call themselves.

Part of events/. Names are text people chose: labels only, so every surface also carries the key.
"""

from signal_rooms.chat.labels import short_fingerprint
from signal_rooms.events.model import RoomNames
from signal_rooms.membership.join.summary import names_from_log, room_name
from signal_rooms.sync import OpenRoom


def lookup_names(room: OpenRoom) -> RoomNames:
    """The names in the room's log."""
    return RoomNames(room_name(room), names_from_log(room))


def name_of(names: RoomNames, key: str) -> str:
    """The name `key` gave, else its short fingerprint."""
    return names.people.get(key) or short_fingerprint(key)

"""signal_rooms.events.sources: one pure function per kind of thing that happens in a room.

Each takes RoomFacts and returns the Founds it sees now; the store drops those already seen.
"""

from signal_rooms.events.sources.conflicts import conflict_rows, conflicts
from signal_rooms.events.sources.facts import (
    Known,
    RoomFacts,
    RoomMemory,
    accepted_items,
    gather,
    room_warnings,
)
from signal_rooms.events.sources.members import members
from signal_rooms.events.sources.messages import messages
from signal_rooms.events.sources.overlaps import overlap_events
from signal_rooms.events.sources.room_changes import room_changes
from signal_rooms.events.sources.shared_files import shared_files

SOURCES = (messages, members, room_changes, overlap_events, conflicts, shared_files)

__all__ = [
    "SOURCES",
    "Known",
    "RoomFacts",
    "RoomMemory",
    "accepted_items",
    "conflict_rows",
    "conflicts",
    "gather",
    "room_changes",
    "room_warnings",
]

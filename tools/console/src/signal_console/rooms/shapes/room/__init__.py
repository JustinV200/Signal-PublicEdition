"""One room as we stand in it, and the one judge of whether we're in it. See README.md.

Part of rooms/shapes; imported through this entry point.
"""

from signal_console.rooms.shapes.room.dm import dm_request, dm_row
from signal_console.rooms.shapes.room.membership import is_unsettled, membership, own_words
from signal_console.rooms.shapes.room.room import (
    action_preview,
    history_rows,
    last_synced,
    room_can,
    standing,
    your_mode,
)

__all__ = [
    "action_preview",
    "dm_request",
    "dm_row",
    "history_rows",
    "is_unsettled",
    "last_synced",
    "membership",
    "own_words",
    "room_can",
    "standing",
    "your_mode",
]

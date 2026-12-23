"""Public API of signal_console.rooms.daemon: the daemon's client and its list of rooms."""

from signal_console.rooms.daemon.client import RoomsClient
from signal_console.rooms.daemon.index import RoomEntry, RoomIndex, room_index
from signal_console.rooms.daemon.record import rooms_state_dir

__all__ = [
    "RoomEntry",
    "RoomIndex",
    "RoomsClient",
    "room_index",
    "rooms_state_dir",
]

"""Public API of signal_console.rooms: the console's client side of the rooms daemon (M4).

Routes also import `signal_console.rooms.shapes`. Nothing here imports
`signal_console.server`, which builds on this package.
"""

from signal_console.rooms.checks import (
    choice_field,
    flag_field,
    hex_field,
    int_field,
    list_field,
    only_fields,
    text_field,
)
from signal_console.rooms.daemon import (
    RoomEntry,
    RoomIndex,
    RoomsClient,
    room_index,
    rooms_state_dir,
)
from signal_console.rooms.errors import RoomsError, bad_request, error_for, no_room
from signal_console.rooms.ids import is_hex
from signal_console.rooms.service import RoomsService, make_rooms_service
from signal_console.rooms.ui_state import RoomsUi, RoomsUiState

__all__ = [
    "RoomEntry",
    "RoomIndex",
    "RoomsClient",
    "RoomsError",
    "RoomsService",
    "RoomsUi",
    "RoomsUiState",
    "bad_request",
    "choice_field",
    "error_for",
    "flag_field",
    "hex_field",
    "int_field",
    "is_hex",
    "list_field",
    "make_rooms_service",
    "no_room",
    "only_fields",
    "room_index",
    "rooms_state_dir",
    "text_field",
]

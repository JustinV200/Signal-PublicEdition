"""signal_rooms.store: the rooms index, per-room settings, room folder names and blocked people."""

from signal_rooms.store.blocks import blocked_keys, counts_as_blocked, is_blocked, set_blocked
from signal_rooms.store.errors import FOLDER_MISSING, FolderGone, StoreError, require_folder
from signal_rooms.store.reset_notice import DROPPABLE, ResetNotice
from signal_rooms.store.restore_hold import RestoreHold
from signal_rooms.store.room_folders import WINDOWS_RESERVED, folder_name, unique_folder
from signal_rooms.store.room_settings import (
    RoomSettings,
    load_room_settings,
    save_room_settings,
    update_room_settings,
)
from signal_rooms.store.rooms_index import (
    ROOM_STATUSES,
    RoomEntry,
    add_room,
    get_room,
    load_rooms,
    remove_room,
    taken_folder_names,
    update_room,
)

__all__ = [
    "DROPPABLE",
    "FOLDER_MISSING",
    "ROOM_STATUSES",
    "WINDOWS_RESERVED",
    "FolderGone",
    "ResetNotice",
    "RestoreHold",
    "RoomEntry",
    "RoomSettings",
    "StoreError",
    "add_room",
    "blocked_keys",
    "counts_as_blocked",
    "folder_name",
    "get_room",
    "is_blocked",
    "load_room_settings",
    "load_rooms",
    "remove_room",
    "require_folder",
    "save_room_settings",
    "set_blocked",
    "taken_folder_names",
    "unique_folder",
    "update_room",
    "update_room_settings",
]

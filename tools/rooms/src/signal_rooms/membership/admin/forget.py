"""Forget a room we're no longer in: off the list, its room data gone, the copy kept or deleted.

Part of membership/admin. Nothing is signed or posted, so no delete here ever reaches the others.
The order matters: first the index row, so sync and the workers let go of the room, then the files.
"""

import logging
from collections.abc import Callable
from pathlib import Path

from signal_rooms.log.rules import is_member
from signal_rooms.membership.admin.deps import AdminDeps, AdminError
from signal_rooms.membership.admin.sign.copy_files import (
    check_room_folder,
    delete_copy_files,
    delete_state_folder,
)
from signal_rooms.membership.join import has_record, join_lock
from signal_rooms.paths import room_state_dir
from signal_rooms.store import RoomEntry, StoreError, get_room, remove_room
from signal_rooms.sync import ROOM_NOT_READY

log = logging.getLogger(__name__)

STILL_IN_TEXT = "You're still in this room. Leave it first."
STILL_JOINING_TEXT = "You're still joining this room. Decline it first."
NOT_SAVED_TEXT = "Signal couldn't save that. Try again."
COPY_STUCK = "the rest of the room's folder"
OUT_STATUSES = ("removed", "ended")


def _refuse_current(deps: AdminDeps, entry: RoomEntry) -> None:
    """Raise AdminError while the room is still ours, being joined, or not yet judged."""
    rooms = deps.engine.rooms
    room = rooms.get(entry.room_id)
    out = entry.status in OUT_STATUSES
    if room is None:
        if not (out or rooms.folder_missing(entry.room_id)):
            raise AdminError(ROOM_NOT_READY)
        return
    # Without a record there is no join to decline (a crash between the two writes).
    if entry.status == "pending" and has_record(deps.state_dir, entry.room_id):
        raise AdminError(STILL_JOINING_TEXT)
    with room.lock:
        arrived = room.view.room_id is not None
        state = room.view.current()
    if not arrived and not out:
        raise AdminError(ROOM_NOT_READY)
    if is_member(state, deps.identity.identity_public_key) and not state.ended:
        raise AdminError(STILL_IN_TEXT)


def _delete_copy(folder: Path, rooms_home: Path, room_id: str) -> list[str]:
    """Delete the copy; what is left, named from the room folder. Never fails the forget."""
    try:
        return delete_copy_files(folder, rooms_home, room_id)
    except (AdminError, OSError) as error:  # moved partway, or unlistable
        log.warning("forgot room %s, but deleting its copy stopped: %s", room_id[:12], error)
        return [COPY_STUCK]


def forget_room(
    deps: AdminDeps,
    room_id: str,
    delete_copy: bool,
    release: Callable[[str], None] = lambda room_id: None,
) -> dict:
    """Drop the room from this PC. Returns `{"forgotten": True, "left": [names]}`.

    `release(room_id)` makes the daemon's workers let go of the room once it is off the list.
    `left` names what couldn't be deleted; the room is forgotten either way.

    Raises:
        AdminError: refused, with nothing changed.
    """
    with join_lock(room_id):  # joining it again waits until everything is gone
        try:
            entry = get_room(deps.state_dir, room_id)
            if entry is None:
                raise AdminError("No such room.")
            _refuse_current(deps, entry)
            folder = Path(entry.folder)
            delete_copy = delete_copy and folder.is_dir()
            if delete_copy:  # refuse before changing anything
                check_room_folder(folder, deps.rooms_home, room_id)
            remove_room(deps.state_dir, room_id)
        except (StoreError, OSError) as error:  # its words may hold a local path
            log.warning("can't forget room %s: %s", room_id[:12], error)
            raise AdminError(NOT_SAVED_TEXT) from error
        deps.engine.rooms.reload()
        release(room_id)
        left = _delete_copy(folder, deps.rooms_home, room_id) if delete_copy else []
        left += delete_state_folder(room_state_dir(deps.state_dir, room_id))
    return {"forgotten": True, "left": left}

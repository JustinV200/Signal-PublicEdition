"""Leave a room, keeping or deleting the local copy.

Part of membership/admin/sign. A leave is cut off like a kick; the owner's leave also needs the
recovery code. copy_files.py deletes the copy.
"""

import logging
from pathlib import Path
from typing import Any

from signal_rooms.log.rules import is_owner
from signal_rooms.membership.admin.deps import AdminDeps, AdminError, open_room, sign
from signal_rooms.membership.admin.sign.copy_files import (
    check_room_folder,
    delete_copy_files,
    name_some,
)
from signal_rooms.membership.admin.sign.owner import recovery_finish
from signal_rooms.store import StoreError, get_room, update_room
from signal_rooms.sync import OpenRoom

log = logging.getLogger(__name__)

NOT_ALL_TEXT = "You left the room, but its files weren't all deleted"


def leave_fields(room: OpenRoom, own_key: str) -> dict[str, Any]:
    """A leave's fields: our last item, the cut-off. The caller holds `room.lock`."""
    last_aseq, last_item = room.items.kick_cutoff(room.view, own_key)
    return {"last_aseq": last_aseq, "last_item": last_item}


def _delete_after_leave(folder: Path, rooms_home: Path, room_id: str) -> None:
    """Delete the copy once the leave is signed.

    Raises:
        AdminError: something is left (the leave itself is already signed, and the words say so).
    """
    try:
        left = delete_copy_files(folder, rooms_home, room_id)
    except AdminError as error:
        raise AdminError(f"{NOT_ALL_TEXT}: {error}") from error
    except OSError as error:  # its own words hold a local path, so they only go in the log
        log.warning("left room %s, but deleting its copy failed: %s", room_id[:12], error)
        raise AdminError(f"{NOT_ALL_TEXT}: its folder couldn't be read.") from error
    if left:
        raise AdminError(
            f"You left the room, but some files couldn't be deleted: {name_some(left)}"
        )


def leave_room(
    deps: AdminDeps, room_id: str, delete_copy: bool, recovery_code: str | None = None
) -> dict:
    """Leave the room. Returns `{"entry": hash, "also": lines, "deleted": bool}`.

    The owner needs the recovery code; for anyone else it is ignored. The room shows `removed`
    at once, or within seconds if the rooms index can't be written now (`reconcile_all`). Deleting
    the copy happens after the leave is signed.

    Raises:
        AdminError: refused, with nothing signed (also when the copy to delete isn't where Signal
            keeps it); or signed but not everything was deleted, which the words say.
    """
    room = open_room(deps, room_id)
    index = get_room(deps.state_dir, room_id)
    if index is None:
        raise AdminError("No such room.")
    if delete_copy:  # refuse before signing anything
        check_room_folder(Path(index.folder), deps.rooms_home, room_id)
    with room.lock:
        own = deps.identity.identity_public_key
        finish = None
        state = room.view.current()
        if is_owner(state, own) and state.dm is None:  # a direct message has no recovery code
            finish = recovery_finish(recovery_code, own)
        signed = sign(deps, room_id, "leave", leave_fields(room, own), finish=finish)
    try:
        update_room(deps.state_dir, room_id, status="removed")
    except (StoreError, OSError) as error:
        # The leave is signed, so finish it; the admin worker sets the status from the log.
        log.warning("left room %s, but its status wasn't saved: %s", room_id[:12], error)
    if delete_copy:
        _delete_after_leave(Path(index.folder), deps.rooms_home, room_id)
    return {**signed, "deleted": delete_copy}

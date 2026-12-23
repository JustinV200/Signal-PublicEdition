"""A direct message's folder: the switch, and making the folder once it is on.

Part of dm/. It is on only while both people said yes; files/ then syncs it like a room's folder.
"""

import logging

from signal_rooms.dm.known import OPEN, Dm, dm_entry, folder_flags, load_dms
from signal_rooms.log.rules import effective_mode
from signal_rooms.membership import EntryRefused, sign_and_append
from signal_rooms.membership.join import JoinDeps, JoinError, names_from_log, open_room
from signal_rooms.store import StoreError, taken_folder_names, unique_folder, update_room

log = logging.getLogger(__name__)


def set_folder(deps: JoinDeps, room_id: str, on: bool) -> dict[str, bool]:
    """Sign our yes, or turn the folder off for both.

    Returns:
        `{"folder", "you", "them"}`.

    Raises:
        JoinError: no such direct message, or it isn't open.
    """
    partner = dm_entry(deps, room_id).dm
    dm: Dm | None = next((d for d in load_dms(deps, partner) if d.entry.room_id == room_id), None)
    if dm is None or dm.status != OPEN:
        raise JoinError("The folder needs both of you in the direct message.")
    now = int(deps.clock())
    try:
        sign_and_append(deps.engine, deps.identity, room_id, "dm_folder", {"on": on}, now)
    except EntryRefused as error:
        raise JoinError(str(error)) from error
    room = open_room(deps, room_id)
    with room.lock:
        state = room.view.current()
    return folder_flags(state, deps.own_key, partner)


def make_folders(deps: JoinDeps) -> None:
    """Give each direct message whose folder is on a folder in the rooms home, named after the
    other person. One failure never stops the others."""
    for dm in load_dms(deps):
        if dm.entry.files_folder is not None or dm.status != OPEN:
            continue
        if effective_mode(dm.log, deps.own_key) != "chat_folder":
            continue
        try:
            _make_folder(deps, dm)
        except (OSError, StoreError, JoinError) as error:
            log.warning("dm: can't make the folder for %s: %s", dm.entry.room_id[:12], error)


def _make_folder(deps: JoinDeps, dm: Dm) -> None:
    name = names_from_log(open_room(deps, dm.entry.room_id)).get(dm.entry.dm) or dm.entry.name
    folder = unique_folder(deps.rooms_home, name, taken_folder_names(deps.state_dir))
    folder.mkdir(parents=True)
    try:
        update_room(deps.state_dir, dm.entry.room_id, files_folder=str(folder))
    except (OSError, StoreError):
        folder.rmdir()  # or every pass would leave another empty one
        raise

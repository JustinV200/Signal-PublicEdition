"""The pending room's folder: made when pairing succeeds, deleted again if the joiner backs out.

Part of membership/join/joiner. Until the join completes the folder holds only `log/` (no file
versions, no posts: D8), so declining may delete it, but only when it is a real folder directly
inside the rooms home that holds nothing else.
"""

import os
import shutil
from functools import partial
from pathlib import Path
from typing import Any

from signal_rooms.log import LOG_KIND, LogStore, LogStoreError
from signal_rooms.membership.join.deps import JoinDeps, JoinError
from signal_rooms.signing import RecordError, verify_record
from signal_rooms.store import (
    RoomEntry,
    StoreError,
    add_room,
    taken_folder_names,
    unique_folder,
)


def _is_link(path: Path) -> bool:
    return path.is_symlink() or os.path.isjunction(path)


def remove_pending_folder(folder: Path, rooms_home: Path) -> bool:
    """Delete `folder` if it is directly inside `rooms_home` and holds only files under `log/`.

    Returns True if it was deleted; anything else is left alone (the person may have put files
    there).
    """
    if _is_link(folder) or not folder.is_dir() or folder.parent.resolve() != rooms_home.resolve():
        return False
    logs = folder / "log"
    for path in folder.rglob("*"):
        if _is_link(path) or (path.is_file() and logs not in path.parents):
            return False
    shutil.rmtree(folder, ignore_errors=True)
    return True


def add_pending_room(deps: JoinDeps, room_id: str, create: dict[str, Any]) -> RoomEntry:
    """Write the create entry into a new folder and add the room to rooms.json as `pending`.

    Raises:
        JoinError: the create entry doesn't check out, or nothing could be written.
    """
    folder = None
    try:
        name = verify_record(create, kind=LOG_KIND).body["name"]
        taken = taken_folder_names(deps.state_dir)
        folder = unique_folder(deps.rooms_home, name, taken)
        LogStore(folder / "log", room_id, partial(verify_record, kind=LOG_KIND)).add(create)
        entry = RoomEntry(room_id, name, str(folder), "pending", int(deps.clock()))
        add_room(deps.state_dir, entry)
        return entry
    except (RecordError, LogStoreError, StoreError, OSError, KeyError) as error:
        if folder is not None:
            remove_pending_folder(folder, deps.rooms_home)
        raise JoinError(f"Couldn't set up the room: {error}") from error

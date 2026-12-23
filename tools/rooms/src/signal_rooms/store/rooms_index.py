"""The rooms index: `<state_dir>/rooms.json` lists every room this install knows.

Only the daemon writes it; a module lock serialises its threads. Bad data raises StoreError, a
room is never silently dropped. File shape: {"v": 1, "rooms": [{"id", "name", "folder",
"status", "added_at"}]}. A direct message's row also has "dm", and may have "files_folder".
"""

import json
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from signal_rooms.checks import is_hex
from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.paths import ROOM_ID_PATTERN
from signal_rooms.store.errors import StoreError
from signal_rooms.store.restore_hold import RestoreHold

INDEX_FILE_NAME = "rooms.json"
INDEX_VERSION = 1
ROOM_STATUSES = ("pending", "member", "removed", "ended")
_FIELDS = {"room_id", "name", "folder", "status", "added_at"}
_OPTIONAL_FIELDS = {"dm", "files_folder"}  # left out of the file while None
_lock = threading.Lock()


@dataclass(frozen=True)
class RoomEntry:
    """One room: id (64 hex), name, absolute folder path text, status and unix added time.

    `dm` is the other person's key in a direct message (None in an ordinary room), whose `folder`
    holds its log; `files_folder` is where its shared files go, once there is one.
    """

    room_id: str
    name: str
    folder: str
    status: str
    added_at: int
    dm: str | None = None
    files_folder: str | None = None


def load_rooms(state_dir: Path, dms: bool = False) -> list[RoomEntry]:
    """Every room in the index, direct messages only if `dms`; `[]` when there is no file.

    Whatever saves the index must load with `dms=True`, or the save would drop them.

    Raises:
        StoreError: Unreadable file, bad JSON, wrong version or a bad field.
    """
    path = state_dir / INDEX_FILE_NAME
    try:
        data = json.loads(read_text(path))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        raise StoreError(f"can't read {INDEX_FILE_NAME}: {error}") from error
    if not isinstance(data, dict) or not _is_version(data.get("v")):
        raise StoreError(f"{INDEX_FILE_NAME} isn't version {INDEX_VERSION}")
    rooms = data.get("rooms")
    if not isinstance(rooms, list):
        raise StoreError(f"{INDEX_FILE_NAME} has no rooms list")
    entries = [_entry_from_json(item) for item in rooms]
    return [entry for entry in entries if dms or entry.dm is None]


def get_room(state_dir: Path, room_id: str) -> RoomEntry | None:
    """The room or direct message with this id, or None."""
    rooms = load_rooms(state_dir, dms=True)
    return next((room for room in rooms if room.room_id == room_id), None)


def taken_folder_names(state_dir: Path) -> list[str]:
    """The names of the folders any room or direct message uses: no new one may take them.

    Raises:
        StoreError: the index can't be read.
    """
    rooms = load_rooms(state_dir, dms=True)
    return [Path(f).name for r in rooms for f in (r.folder, r.files_folder) if f]


def add_room(state_dir: Path, entry: RoomEntry) -> None:
    """Add a room. A room made or joined after a restore is never held (restore_hold.py).

    Raises:
        StoreError: The id is already there, a field is bad or the restore hold can't be read.
        OSError: A file couldn't be written.
    """
    _check_entry(entry)
    with _lock:
        rooms = load_rooms(state_dir, dms=True)
        if any(room.room_id == entry.room_id for room in rooms):
            raise StoreError(f"room {entry.room_id} is already in the index")
        RestoreHold(state_dir).release(entry.room_id)  # first: listed means already free
        _save(state_dir, [*rooms, entry])


def update_room(state_dir: Path, room_id: str, **changes: Any) -> RoomEntry:
    """Change fields of one room and return it.

    Raises:
        StoreError: Unknown room, unknown or bad field (the id can't change).
    """
    with _lock:
        rooms = load_rooms(state_dir, dms=True)
        index = next((i for i, room in enumerate(rooms) if room.room_id == room_id), None)
        if index is None:
            raise StoreError(f"no room {room_id}")
        bad = set(changes) - (_FIELDS - {"room_id"} | _OPTIONAL_FIELDS)
        if bad:
            raise StoreError(f"can't change {sorted(bad)}")
        updated = replace(rooms[index], **changes)
        _check_entry(updated)
        rooms[index] = updated
        _save(state_dir, rooms)
        return updated


def remove_room(state_dir: Path, room_id: str) -> None:
    """Drop a room from the index.

    Raises:
        StoreError: No such room.
    """
    with _lock:
        rooms = load_rooms(state_dir, dms=True)
        kept = [room for room in rooms if room.room_id != room_id]
        if len(kept) == len(rooms):
            raise StoreError(f"no room {room_id}")
        _save(state_dir, kept)


def _is_version(value: Any) -> bool:
    """True for the int 1 only (JSON `true` equals 1 in Python, so check the type)."""
    return type(value) is int and value == INDEX_VERSION


def _save(state_dir: Path, rooms: list[RoomEntry]) -> None:
    items = [
        {
            "id": r.room_id,
            "name": r.name,
            "folder": r.folder,
            "status": r.status,
            "added_at": r.added_at,
            **{k: v for k in sorted(_OPTIONAL_FIELDS) if (v := getattr(r, k)) is not None},
        }
        for r in rooms
    ]
    write_json_atomic(state_dir / INDEX_FILE_NAME, {"v": INDEX_VERSION, "rooms": items})


def _entry_from_json(item: Any) -> RoomEntry:
    required = (_FIELDS - {"room_id"}) | {"id"}
    if not isinstance(item, dict) or not required <= set(item) <= required | _OPTIONAL_FIELDS:
        raise StoreError(f"bad room entry in {INDEX_FILE_NAME}")
    optional = {key: item[key] for key in _OPTIONAL_FIELDS & set(item)}
    entry = RoomEntry(
        *(item[k] for k in ("id", "name", "folder", "status", "added_at")), **optional
    )
    _check_entry(entry)
    return entry


def _check_entry(entry: RoomEntry) -> None:
    """Raise StoreError unless every field has the right type and shape."""
    texts = (entry.room_id, entry.name, entry.folder, entry.status)
    if not all(isinstance(text, str) for text in texts):
        raise StoreError("a room's id, name, folder and status must be text")
    if not ROOM_ID_PATTERN.fullmatch(entry.room_id):
        raise StoreError("a room id is 64 lowercase hex characters")
    if not entry.name or not entry.folder:
        raise StoreError("a room needs a name and a folder")
    if entry.status not in ROOM_STATUSES:
        raise StoreError(f"room status must be one of {', '.join(ROOM_STATUSES)}")
    if isinstance(entry.added_at, bool) or not isinstance(entry.added_at, int):
        raise StoreError("added_at must be a whole number of seconds")
    if entry.dm is not None and not is_hex(entry.dm):
        raise StoreError("dm must be a key")
    if entry.files_folder is not None and not isinstance(entry.files_folder, str):
        raise StoreError("files_folder must be text")

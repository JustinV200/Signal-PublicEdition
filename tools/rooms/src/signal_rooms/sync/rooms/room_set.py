"""RoomSet: the install's open rooms, kept in step with `rooms.json`.

Part of sync/rooms. Every room in the index is opened, whatever its status, so a removed or ended
room still swaps its log. The ticker calls `reload` every few seconds; it opens new rooms and drops
the ones that left the index. A room whose folder is missing at the first try stays closed until
the daemon restarts: a folder being copied back would load half full, and our next post would reuse
numbers we already signed.
"""

import logging
import threading
from pathlib import Path

from signal_rooms.store import FOLDER_MISSING, RestoreHold, RoomEntry, StoreError, load_rooms
from signal_rooms.sync.rooms.room import OpenRoom

logger = logging.getLogger(__name__)
# Said by reads that need the room's log or items before we have them: the room isn't open yet
# (the daemon just started, or reading its folder failed), or, for chat, it opened with an empty log
# (the log hasn't arrived). An empty answer would read as "nothing here".
ROOM_NOT_READY = "This room isn't ready yet. Try again in a moment."


class RoomSet:
    """The open rooms by id. Safe to call from several threads."""

    def __init__(self, state_dir: Path, own_key: str) -> None:
        self._state_dir = state_dir
        self._own_key = own_key
        self.hold = RestoreHold(state_dir)
        self._lock = threading.Lock()
        self._rooms: dict[str, OpenRoom] = {}
        self._missing: set[str] = set()  # closed until restart: no folder at the first try
        self._reloading = threading.Lock()  # one reload at a time, without holding up `get`

    def reload(self) -> bool:
        """Open new rooms and drop removed ones; True if the set changed.

        An unreadable index keeps the old set. A room whose folder can't be read is logged and
        skipped until the next reload; one whose folder is missing, until the daemon restarts.
        """
        with self._reloading:
            try:
                entries = load_rooms(self._state_dir, dms=True)
            except StoreError as error:
                logger.warning("sync: can't read the rooms index: %s", error)
                return False
            # Looked at before `_lock`: a dead network drive can take seconds to answer.
            there = {
                entry.room_id
                for entry in entries
                if entry.room_id not in self._rooms
                and entry.room_id not in self._missing
                and Path(entry.folder).is_dir()
            }
            with self._lock:
                return self._apply({entry.room_id: entry for entry in entries}, there)

    def _apply(self, wanted: dict[str, RoomEntry], there: set[str]) -> bool:
        """Match the open rooms to `wanted`; `there` are the unopened ones with a folder."""
        before = set(self._rooms)
        for room_id in before - set(wanted):
            del self._rooms[room_id]
        self._missing.intersection_update(wanted)  # a room forgotten and joined anew starts afresh
        for room_id, entry in wanted.items():
            if room_id in self._rooms:
                self._rooms[room_id].index_status = entry.status
            elif room_id in there:
                self._open(entry)
            elif room_id not in self._missing:
                self._missing.add(room_id)
                logger.warning("sync: room %s stays closed: its folder is missing", room_id)
        return set(self._rooms) != before

    def _open(self, entry: RoomEntry) -> None:
        """Open and load one room; a folder that can't be read is logged and left out."""
        room = OpenRoom(entry, self._own_key, self.hold)
        try:
            room.load()
        except OSError as error:
            logger.warning("sync: can't open room %s: %s", entry.room_id, error)
            return
        self._rooms[entry.room_id] = room

    def folder_missing(self, room_id: str) -> str | None:
        """FOLDER_MISSING when the room is closed because its folder was missing, else None."""
        with self._lock:
            return FOLDER_MISSING if room_id in self._missing else None

    def get(self, room_id: str) -> OpenRoom | None:
        """The open room with this id, or None."""
        with self._lock:
            return self._rooms.get(room_id)

    def all(self, dms: bool = False) -> list[OpenRoom]:
        """Every open room, sorted by id; direct messages only if `dms` (`get` finds any)."""
        with self._lock:
            rooms = [self._rooms[room_id] for room_id in sorted(self._rooms)]
        return [room for room in rooms if dms or not room.dm]

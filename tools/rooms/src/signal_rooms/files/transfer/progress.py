"""What `/files/list` shows about a file that isn't synced yet: bytes so far, or why it waits.

Part of files/transfer. The transfer thread writes it and the route reads it, so every method
takes one lock.
"""

import threading
from collections.abc import Collection
from typing import Any

from signal_rooms.files import FileRow, path_key


class Progress:
    """Bytes done per (room, sha256) while they are coming, and a note per (room, path key)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._done: dict[tuple[str, str], int] = {}
        self._notes: dict[tuple[str, str], str] = {}

    def advance(self, room_id: str, sha256: str, done: int) -> None:
        """Bytes are coming: `done` of them are held."""
        with self._lock:
            self._done[(room_id, sha256)] = done

    def stalled(self, room_id: str, sha256: str) -> None:
        """Nothing is coming for this content now (or it is placed)."""
        with self._lock:
            self._done.pop((room_id, sha256), None)

    def note(self, room_id: str, key: str, words: str | None) -> None:
        """Say why a path waits (None clears it)."""
        with self._lock:
            if words is None:
                self._notes.pop((room_id, key), None)
            else:
                self._notes[(room_id, key)] = words

    def keep_only(self, room_id: str, shas: Collection[str], keys: Collection[str]) -> None:
        """Forget the room's contents not in `shas` and paths not in `keys`."""
        with self._lock:
            for table, wanted in ((self._done, shas), (self._notes, keys)):
                for entry in [e for e in table if e[0] == room_id and e[1] not in wanted]:
                    del table[entry]

    def describe(self, room_id: str, row: FileRow) -> dict[str, Any]:
        """One file row as the `/files/list` route shows it."""
        with self._lock:
            done = self._done.get((room_id, row.sha256))
            waits = self._notes.get((room_id, path_key(row.path)))
        state = "synced" if row.synced else "waiting for sync" if done is None else "syncing"
        shown: dict[str, Any] = {
            "path": row.path,
            "size": row.size,
            "author": row.author,
            "version": row.version,
            "ts": row.ts,
            "state": state,
            "synced_at": row.synced_at,
            "executable": row.executable,
            "conflict": row.conflict,
        }
        if state == "syncing":
            shown["done"] = done
        note = row.note or ("" if row.synced else waits)
        if note:
            shown["note"] = note
        return shown

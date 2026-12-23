"""The reports other members sent us, one file per member per room.

Part of membership/report. `<state>/rooms/<room>/reports/<key>.json`. `accept` runs on the inbox
thread under the room's lock, so it only touches memory (an owner-only write runs icacls, which
is slow); `flush` writes later, on the worker thread.
"""

import json
import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from signal_rooms.membership.report.schema import check_report
from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.paths import ROOM_ID_PATTERN, room_state_dir

log = logging.getLogger(__name__)
MIN_GAP_S = 60  # one accepted report per member per room in this long
_FOLDER = "reports"

# {"at": int, "report": {...}, "membership": ours and theirs when it arrived}
Entry = dict[str, Any]


class ReceivedReports:
    """Thread-safe store of received reports: memory first, disk on `flush`."""

    def __init__(self, state_dir: Path, clock: Callable[[], float]) -> None:
        self._state_dir = state_dir
        self._clock = clock
        self._lock = threading.Lock()
        self._rooms: dict[str, dict[str, Entry]] = {}
        self._loaded: set[str] = set()
        self._dirty: set[tuple[str, str]] = set()
        self._deleted: set[tuple[str, str]] = set()

    def accept(self, room_id: str, key: str, report: dict[str, Any], membership: str) -> None:
        """Keep a checked report in memory, replacing the member's old one.

        Raises:
            ValueError: their last one in this membership was under a minute ago.
        """
        now = int(self._clock())
        with self._lock:
            entries = self._rooms.setdefault(room_id, {})
            old = entries.get(key)
            # Not counted: a report of an ended membership, or one from before a clock set back.
            if old and old["membership"] == membership and 0 <= now - old["at"] < MIN_GAP_S:
                raise ValueError("too soon after your last report")
            entries[key] = {"at": now, "report": report, "membership": membership}
            self._dirty.add((room_id, key))
            self._deleted.discard((room_id, key))

    def for_room(self, room_id: str) -> dict[str, Entry]:
        """Member key -> `{"at", "report", "membership"}`."""
        self._load(room_id)
        with self._lock:
            return dict(self._rooms.get(room_id, {}))

    def drop_stale(self, room_id: str, membership: Callable[[str], str | None]) -> None:
        """Drop every report whose membership has ended (the files go on the next `flush`).

        `membership` gives the name a member's report must carry now, or None for a non-member.
        It is asked after the entries were listed, and only the very entries listed are dropped,
        so a report accepted meanwhile is never judged by an older log.
        """
        seen = self.for_room(room_id)
        stale = {key: e for key, e in seen.items() if membership(key) != e["membership"]}
        with self._lock:
            entries = self._rooms[room_id]
            for key, entry in stale.items():
                if entries.get(key) is entry:
                    del entries[key]
                    self._dirty.discard((room_id, key))
                    self._deleted.add((room_id, key))

    def drop_room(self, room_id: str) -> None:
        """Drop every report of the room."""
        self.drop_stale(room_id, lambda _: None)

    def flush(self) -> None:
        """Write the changed reports and delete the dropped ones; a failure is retried."""
        with self._lock:
            deleted, self._deleted = self._deleted, set()
            dirty, self._dirty = self._dirty, set()
            writes = [(room, key, self._rooms[room][key]) for room, key in dirty]
        for room, key in deleted:
            try:
                self._path(room, key).unlink(missing_ok=True)
            except OSError as error:
                log.warning("report: can't delete a report: %s", error)
                with self._lock:
                    self._deleted.add((room, key))
        for room, key, entry in writes:
            try:
                write_json_atomic(self._path(room, key), entry)
            except OSError as error:
                log.warning("report: can't save a report: %s", error)
                with self._lock:
                    if key in self._rooms.get(room, {}):
                        self._dirty.add((room, key))

    def _path(self, room_id: str, key: str) -> Path:
        return room_state_dir(self._state_dir, room_id) / _FOLDER / f"{key}.json"

    def _files(self, room_id: str) -> list[Path]:
        folder = room_state_dir(self._state_dir, room_id) / _FOLDER
        # A key has the same shape as a room id (64 hex); temp files and strays are left out.
        return [p for p in folder.glob("*.json") if ROOM_ID_PATTERN.fullmatch(p.stem)]

    def _load(self, room_id: str) -> None:
        """Read the room's files once; what arrived since start-up wins over the file.

        A file that can't be read is left alone and the room is read again next time; only one
        whose content was read and is invalid is deleted.
        """
        with self._lock:
            if room_id in self._loaded:
                return
        stored: dict[str, Entry] = {}
        unusable: list[str] = []
        has_unread = False
        for path in self._files(room_id):
            try:
                data = json.loads(read_text(path))
                stored[path.stem] = {
                    "at": int(data["at"]),
                    "report": check_report(data["report"]),
                    "membership": str(data["membership"]),
                }
            except OSError as error:
                log.warning("report: can't read a report yet: %s", type(error).__name__)
                has_unread = True
            except (ValueError, KeyError, TypeError) as error:
                log.warning("report: dropping a bad report file: %s", type(error).__name__)
                unusable.append(path.stem)
        with self._lock:
            if room_id in self._loaded:  # another thread was first; it may have dropped some
                return
            entries = self._rooms.setdefault(room_id, {})
            self._deleted.update((room_id, key) for key in unusable if key not in entries)
            for key, entry in stored.items():
                if (room_id, key) not in self._deleted:
                    entries.setdefault(key, entry)
            if not has_unread:
                self._loaded.add(room_id)

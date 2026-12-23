"""The files worker: scans every member room's folder and posts file versions.

It reads the `room_content` component (published by U13a) at tick time, never in `make`: workers
start in name order, so `files` starts before `sync`. Until the component exists it does nothing.
"""

import logging
import threading
from functools import partial
from pathlib import Path

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.files import FileSync, SyncState
from signal_rooms.paths import room_state_dir
from signal_rooms.store import RoomEntry, StoreError, get_room, load_rooms
from signal_rooms.sync import admission_of

log = logging.getLogger(__name__)
SCAN_EVERY_S = 2.0
OUT_STATUSES = ("removed", "ended")


def _folder_of(entry: RoomEntry) -> str | None:
    """Where the room's shared files are: a direct message's `folder` holds only its log, which
    must never be synced as files."""
    return entry.folder if entry.dm is None else entry.files_folder


class FilesWorker:
    """Owns one FileSync per member room."""

    name = "files"

    def __init__(self, context: DaemonContext) -> None:
        self._context = context
        self._syncs: dict[str, FileSync] = {}
        self._lock = threading.Lock()
        self._passing = threading.Lock()  # held for a whole pass over the rooms

    def for_room(self, room_id: str) -> FileSync | None:
        """The room's FileSync (built on demand), or None unless we are a member of it and, in a
        direct message, its folder has been made.
        """
        entry = get_room(self._context.state_dir, room_id)
        if entry is None or entry.status != "member" or _folder_of(entry) is None:
            return None
        return self._sync_of(entry)

    def _sync_of(self, entry: RoomEntry) -> FileSync:
        """The one FileSync of a listed room, whatever its status."""
        with self._lock:
            if entry.room_id not in self._syncs:
                folder = room_state_dir(self._context.state_dir, entry.room_id)
                self._syncs[entry.room_id] = FileSync(
                    entry.room_id,
                    Path(_folder_of(entry)),
                    SyncState(folder / "files.json"),
                    admission=partial(self._admission, entry.room_id),
                )
            return self._syncs[entry.room_id]

    def _admission(self, room_id: str) -> str | None:
        """What names our membership of the room; None until the sync engine can say."""
        engine = self._context.components.get("sync")
        return None if engine is None else admission_of(engine, room_id)

    def tick_all(self) -> None:
        """Scan every member room once and drop the record of every room we were put out of
        (or that ended); one bad room never stops the others.
        """
        with self._passing:
            self._tick_listed()

    def forget_room(self, room_id: str) -> None:
        """The room left the index: drop its FileSync, after any pass or placement in hand, so
        nothing writes its record again and joining it anew starts afresh."""
        with self._passing, self._lock:  # a pass that still listed the room is over
            sync = self._syncs.pop(room_id, None)
        if sync is not None:
            with sync.lock:
                pass

    def _tick_listed(self) -> None:
        """`tick_all`'s pass; the caller holds `_passing`."""
        content = self._context.components.get("room_content")
        try:
            rooms = load_rooms(self._context.state_dir, dms=True)
        except (OSError, StoreError) as error:
            log.warning("files: can't read the rooms index: %s", error)
            return
        for room in rooms:
            if _folder_of(room) is None:
                continue
            try:
                if room.status in OUT_STATUSES:
                    self._sync_of(room).forget()
                elif room.status == "member" and content is not None:
                    self._sync_of(room).tick(content)
            except Exception:  # one bad room must not stop the others
                log.exception("files: room %s failed", room.room_id)

    def run(self, stop: threading.Event) -> None:
        """Scan until `stop` is set."""
        while not stop.wait(SCAN_EVERY_S):
            self.tick_all()


def make(context: DaemonContext) -> FilesWorker:
    """Build the worker and publish it as the `files` component."""
    worker = FilesWorker(context)
    context.add_component("files", worker)
    return worker

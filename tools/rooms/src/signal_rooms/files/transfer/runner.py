"""One tick a second: make every room's folder follow the room's files.

Part of files/transfer. Per room, under `FileSync.lock`, copy the records and the manifest, refresh
what we serve and plan (plan.py). Then rename and repoint, place what this disk can supply, fetch
the rest for all rooms together (fetch.py), and remove last. A refusal or disk error is a note on
the path and a 60 s wait for that step. The engine is never called under `FileSync.lock` except to
read the manifest and as place.py does.
"""

import errno
import logging
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from signal_rooms.files import FILE_VERSION, FilePathError, FileSync, safe_room_path
from signal_rooms.files.transfer.disk import PlaceRefused, remove_old_temps
from signal_rooms.files.transfer.fetch import Fetcher, Want
from signal_rooms.files.transfer.parts import PartStore
from signal_rooms.files.transfer.place import (
    NO_SPACE,
    place_version,
    remove_path,
    rename_in_place,
    repoint,
)
from signal_rooms.files.transfer.plan import Step, plan_room
from signal_rooms.files.transfer.progress import Progress
from signal_rooms.files.transfer.serve import ServeIndex
from signal_rooms.files.transfer.space import within_space
from signal_rooms.paths import room_state_dir
from signal_rooms.sync import SyncEngine

log = logging.getLogger(__name__)
RETRY_S = 60.0


@dataclass
class _Room:
    """One room's work this tick. `unplaced` are the places not done yet, by path key."""

    sync: FileSync
    parts: PartStore
    steps: list[Step]
    unplaced: dict[str, Step]


class TransferRunner:
    """Fetches and places files for every room; also owns the serve index and the progress."""

    def __init__(
        self, state_dir: Path, syncs: Callable[[str], FileSync | None], engine: SyncEngine
    ) -> None:
        self._state_dir = state_dir
        self._syncs = syncs
        self._engine = engine
        self.index = ServeIndex()
        self.progress = Progress()
        self._fetcher = Fetcher(engine, self.progress)
        self._seen: set[str] = set()  # rooms we have synced since the start
        self._retry_at: dict[tuple[str, str], float] = {}  # (room, step token)
        self._no_copy_until: dict[tuple[str, str], float] = {}  # (room, item): ask members instead
        self._warned: set[tuple[str, str, str]] = set()

    def tick_all(self, stop: threading.Event) -> None:
        """Run one tick of every room; one bad room never stops the others."""
        listed = [room.room_id for room in self._engine.rooms.all(dms=True)]
        for gone in self._seen - set(listed):
            self._safely(gone, self._leave, gone)
        rooms: dict[str, _Room] = {}
        for room_id in listed:
            room = self._safely(room_id, self._plan, room_id)
            if room is not None:
                rooms[room_id] = room
        for room_id, room in rooms.items():
            self._safely(room_id, self._local_steps, room, stop)
        self._fetch(rooms, stop)
        for room_id, room in rooms.items():
            self._safely(room_id, self._removes, room, stop)

    def _safely(self, room_id: str, action: Callable, *args: object):
        """`action(*args)`, or None after logging what it raised."""
        try:
            return action(*args)
        except Exception:  # one bad room must not stop the others
            log.exception("transfer: room %s failed", room_id)
            return None

    def _transfer_folder(self, room_id: str) -> Path:
        return room_state_dir(self._state_dir, room_id) / "transfer"

    def _leave(self, room_id: str) -> None:
        """We aren't in the room any more: serve nothing and delete its parts.

        Raises:
            OSError: a part can't be deleted.
        """
        self.index.drop(room_id)
        self.progress.keep_only(room_id, (), ())
        if self._transfer_folder(room_id).is_dir():
            shutil.rmtree(self._transfer_folder(room_id))
        self._seen.discard(room_id)

    def _plan(self, room_id: str) -> _Room | None:
        """Refresh what we serve and plan the room's steps; None when we can't sync it."""
        sync = self._syncs(room_id)
        if sync is None:
            self._leave(room_id)
            return None
        if room_id not in self._seen:
            remove_old_temps(sync.folder)
            self._seen.add(room_id)
        if not self._engine.content.can_post(room_id, FILE_VERSION):
            self.index.drop(room_id)
            return None
        with sync.lock:
            if not sync.is_current():  # an old record would let a place overwrite newer bytes
                return None
            records = dict(sync.state.items())
            manifest = sync.manifest(self._engine.content)
            retired = sync.retired_copies(self._engine.content)
        self.index.refresh(room_id, sync.folder, list(records.items()))
        steps = plan_room(manifest, records, retired)
        places = {step.key: step for step in steps if step.action == "place"}
        parts = PartStore(self._transfer_folder(room_id))
        shas = {step.version.sha256 for step in places.values()}
        parts.keep_only(shas)
        self.progress.keep_only(room_id, shas, {step.key for step in steps})
        self._forget_waits(room_id, {step.token for step in steps})
        return _Room(sync, parts, steps, places)

    def _forget_waits(self, room_id: str, tokens: set[str]) -> None:
        for table in (self._retry_at, self._no_copy_until):
            for key in [k for k in table if k[0] == room_id and k[1] not in tokens]:
                del table[key]

    def _is_due(self, room: _Room, step: Step) -> bool:
        return self._retry_at.get((room.sync.room_id, step.token), 0.0) <= time.monotonic()

    def _local_steps(self, room: _Room, stop: threading.Event) -> None:
        """Renames and repoints, then the places this disk can supply."""
        content = self._engine.content
        for step in room.steps:
            if stop.is_set() or not self._is_due(room, step):
                continue
            if step.action == "rename":
                self._attempt(room, step, rename_in_place, room.sync, content, step.version)
            elif step.action == "repoint":
                self._attempt(room, step, repoint, room.sync, content, step.version)
            elif step.action == "place":
                self._place_from_disk(room, step)

    def _place_from_disk(self, room: _Room, step: Step) -> None:
        """Place a whole part, or else copy a file we hold with the same content."""
        version = step.version
        try:
            part = room.parts.check(version.sha256, version.size)
        except OSError as error:
            self._refuse(room, step, f"disk problem: {error.strerror}")
            return
        if part is not None:
            self._place(room, step, part)
            return
        copy = (room.sync.room_id, version.item)
        found = self.index.find(room.sync.room_id, version.sha256)
        if found is None or self._no_copy_until.get(copy, 0.0) > time.monotonic():
            return
        folder, helds = found
        try:
            source = safe_room_path(folder, helds[0].path)
            place_version(room.sync, self._engine.content, version, source)
        except (PlaceRefused, FilePathError, OSError) as error:
            log.info("transfer: can't copy our own file for %s: %s", step.key, error)
            self._no_copy_until[copy] = time.monotonic() + RETRY_S
            return
        self._placed(room, step)

    def _place(self, room: _Room, step: Step, part: Path) -> None:
        if self._attempt(
            room, step, place_version, room.sync, self._engine.content, step.version, part
        ):
            self._placed(room, step)

    def _placed(self, room: _Room, step: Step) -> None:
        """Forget the content's part once no other path waits for it."""
        del room.unplaced[step.key]
        self.progress.note(room.sync.room_id, step.key, None)
        sha = step.version.sha256
        if all(other.version.sha256 != sha for other in room.unplaced.values()):
            self.progress.stalled(room.sync.room_id, sha)
            self._safely(room.sync.room_id, room.parts.drop, sha)

    def _attempt(self, room: _Room, step: Step, action: Callable, *args: object) -> bool:
        """Run one disk step; False after noting why it was refused."""
        try:
            action(*args)
        except PlaceRefused as error:
            self._refuse(room, step, str(error))
        except OSError as error:  # its text holds local paths: the note gets only the reason
            log.warning("transfer: %s: %s", step.key, error)
            words = NO_SPACE if error.errno == errno.ENOSPC else f"disk problem: {error.strerror}"
            self._refuse(room, step, words)
        else:
            self.progress.note(room.sync.room_id, step.key, None)
            return True
        return False

    def _refuse(self, room: _Room, step: Step, words: str) -> None:
        room_id = room.sync.room_id
        self.progress.note(room_id, step.key, words)
        self._retry_at[(room_id, step.token)] = time.monotonic() + RETRY_S
        if (room_id, step.key, words) not in self._warned:
            self._warned.add((room_id, step.key, words))
            log.warning("transfer: %s: %s", step.key, words)

    def _wants(self, room: _Room) -> list[tuple[Want, Path]]:
        """The contents this room needs, one per sha256, each with the room folder."""
        by_sha: dict[str, list[Step]] = {}
        for step in room.unplaced.values():
            if self._is_due(room, step):
                by_sha.setdefault(step.version.sha256, []).append(step)
        wants = []
        for sha, steps in by_sha.items():
            size, keys = steps[0].version.size, tuple(step.key for step in steps)
            want = Want(room.sync.room_id, sha, size, keys, room.parts)
            wants.append((want, room.sync.folder))
        return wants

    def _fetch(self, rooms: dict[str, _Room], stop: threading.Event) -> None:
        """Fetch for every room together, placing each content as soon as it is whole."""
        needed: list[tuple[Want, Path]] = []
        for room_id, room in rooms.items():
            needed += self._safely(room_id, self._wants, room) or []
        wants, waiting = within_space(needed, self._state_dir)
        for want, words in waiting:
            for key in want.keys:
                self.progress.note(want.room_id, key, words)

        def whole(want: Want, part: Path) -> None:
            room = rooms[want.room_id]
            for key in want.keys:
                self._safely(want.room_id, self._place, room, room.unplaced[key], part)

        self._safely("(all)", self._fetcher.fetch, wants, stop, whole)

    def _removes(self, room: _Room, stop: threading.Event) -> None:
        """Remove what the room deleted, but never the copy an undone place may need."""
        needed = {step.version.sha256 for step in room.unplaced.values()}
        for step in room.steps:
            if stop.is_set() or step.action != "remove" or not self._is_due(room, step):
                continue
            if step.record.sha256 in needed:
                continue
            self._attempt(room, step, remove_path, room.sync, self._engine.content, step.key)

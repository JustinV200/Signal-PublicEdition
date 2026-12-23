"""One room's folder scanner: local changes become signed file versions.

Part of files/. `FileSync.tick` runs every 2 s from the files worker; transfer shares the instance,
its lock and its record. Nothing here writes into the room folder; deletes go through `brake/`.
"""

import logging
import os
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any, Protocol

from signal_rooms.content import ItemError
from signal_rooms.files.brake import DeleteBrake, forget_deleted, name_blocker, post_due
from signal_rooms.files.changes import (
    Decision,
    decide_found,
    decide_present,
    decide_unrecorded,
    replaces,
)
from signal_rooms.files.folder_mark import FolderMarkError, folder_mark
from signal_rooms.files.manifest import (
    ManifestEntry,
    accepted_versions,
    build_manifest,
    retired_keys,
)
from signal_rooms.files.reading import HashCache
from signal_rooms.files.room_paths import FilePathError
from signal_rooms.files.rows import FileRow, file_rows
from signal_rooms.files.sync_state import SyncRecord, SyncState
from signal_rooms.files.version import (
    FILE_VERSION,
    FileVersion,
    FileVersionError,
    tombstone_fields,
    version_fields,
)
from signal_rooms.files.walk import FolderScan, LocalFile, folder_identity, scan_folder
from signal_rooms.signing import SignedRecord

log = logging.getLogger(__name__)


class RoomContent(Protocol):
    """What the scanner needs from the room's content (U13a publishes it as `room_content`)."""

    def can_post(self, room_id: str, item_type: str) -> bool:
        """True when we may post this item type now (a refused post still burns an aseq)."""

    def post(self, room_id: str, item_type: str, fields: Mapping[str, Any]) -> SignedRecord:
        """Sign with our key and endpoint at now, under the room's lock. Raises ItemError."""

    def accepted(self, room_id: str, item_type: str) -> list[tuple[SignedRecord, dict]]:
        """Accepted items of that type whose fields we hold."""


class FileSync:
    """Scans one room folder and posts a version per local change."""

    def __init__(
        self,
        room_id: str,
        folder: Path,
        state: SyncState,
        *,
        admission: Callable[[], str | None],
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """Load the sync record. U23 holds `lock` while it places a file and records it.
        `admission` names our current membership of the room, or None while that isn't known.
        `monotonic` times the delete brake.
        """
        self.room_id = room_id
        self.folder = folder
        self.state = state
        self.lock = threading.Lock()
        self.brake = DeleteBrake(monotonic)
        self._clock = clock
        self._admission = admission
        self._hashes = HashCache()
        self._warned: set[tuple] = set()
        state.load()
        self.brake.restore(state.brake)

    def tick(self, content: RoomContent) -> list[SignedRecord]:
        """Scan once and post what changed; returns the records posted.
        Nothing is posted when we may not post file versions, our membership can't be named, or
        the folder is missing. A missing or replaced folder, or a new membership, starts the
        record fresh, so it never reads as the person deleting files.
        """
        if not content.can_post(self.room_id, FILE_VERSION):
            with self.lock:
                self.brake.pause()
            return []
        posted: list[SignedRecord] = []
        # The scan is inside the lock so U23 can't place or remove a file between scan and passes.
        with self.lock:
            scan = self.look()
            if scan is None:
                return []
            for clash in scan.clashes:
                self._warn_once(("clash", clash), "skipping %s: same key as another", clash)
            versions = self._versions(content)
            manifest = build_manifest(versions)
            known = frozenset(key for key, _ in self.state.items())  # before any change
            forget_deleted(self, scan, manifest)
            self._present_pass(scan, (manifest, versions), content, posted)
            posted += post_due(self, scan, (manifest, known), content)
            self.state.save()
        return posted

    def is_current(self) -> bool:
        """False for a record left from an earlier membership; a scan resets it. Hold `lock`."""
        return not self.state.is_from_another(self._admission())

    def look(self) -> FolderScan | None:
        """Scan the folder and tie the record to it, starting fresh when it was another's. None
        when there is nothing to act on; a gone or unmarkable folder also resets it. Hold `lock`."""
        admission = self._admission()
        scan = None if admission is None else self._claimed_scan(admission)
        if scan is None:
            self.brake.pause()
        return scan

    def _claimed_scan(self, admission: str) -> FolderScan | None:
        """`look` once our membership is known."""
        scan = scan_folder(self.folder)
        if scan is None:
            if not os.path.isdir(self.folder):
                self._reset()
            return None
        # The mark is read after the scan: a folder emptied meanwhile has lost it.
        if not self._claim(scan.folder_id, admission, scan):
            return None
        return scan

    def _claim(self, identity: str, admission: str, scan: FolderScan | None) -> bool:
        """Tie the record to the folder with this identity and to our membership, starting it
        fresh first when it was another's. False (and reset) when the folder can't be marked."""
        try:
            mark = folder_mark(self.folder)
        except FolderMarkError as error:
            self._warn_once(("mark",), "not syncing our changes: %s", error)
            self._reset()
            return False
        folder = f"{identity}:{mark}"
        if self.state.is_stale(folder, admission):
            self._reset()
        present = None if scan is None else set(scan.files)
        self.state.claim(folder, admission, present, scan.unlisted if scan else ())
        return True

    def _reset(self) -> None:
        """Start the record fresh, saved at once. The caller holds `lock`."""
        self.state.reset()
        self.brake.reset()
        self._hashes.forget()  # another folder's file may share a size and mtime
        self.state.save()

    def forget(self) -> None:
        """Drop the record: our membership was interrupted, so no missing file is a delete."""
        with self.lock:
            self._reset()

    def _present_pass(self, scan: FolderScan, room: tuple, content: RoomContent, out: list):
        """Decide and apply for every file on disk; `room` is (manifest, accepted versions)."""
        manifest, versions = room
        history: dict[str, list[FileVersion]] = defaultdict(list)
        for version in versions:
            history[version.key].append(version)
        blocked = name_blocker(self, scan)
        for key, local in sorted(scan.files.items()):
            record = self.state.get(key)
            if record is None and blocked(key):
                continue  # posted once the delete of what had its name has gone out
            sha = self._sha(local, record)
            if sha is None:
                continue
            current, found = manifest.get(key), None
            if record is None and current and self.state.is_unchecked(key):
                found = decide_found(sha, current, history[key])
            elif record and sha != record.sha256:
                found = decide_unrecorded(sha, record, current, history[key])
            decision = found or decide_present(local, sha, record, current)
            self._apply(decision, (key, local, sha, record), content, out)

    def _sha(self, local: LocalFile, record: SyncRecord | None) -> str | None:
        """The file's sha256, or None (with a warning if it can't be read)."""
        try:
            return self._hashes.sha(self.folder, local, record)
        except (OSError, FilePathError) as error:
            stamp = (local.size, local.mtime_ns)
            self._warn_once((local.key, *stamp), "can't read %s: %s", local.path, error)
            return None

    def _apply(self, decision: Decision, what: tuple, content: RoomContent, out: list) -> None:
        """Carry out one decision for a file on disk: (key, file, sha256, record or None)."""
        key, local, sha, record = what
        if decision.action == "touch":
            self.state.put(key, replace(record, size=local.size, mtime_ns=local.mtime_ns))
        elif decision.action == "adopt":
            self._record(key, local, sha, decision.base[0])
        elif decision.action == "post":
            self._post(decision, what, content, out)

    def _record(self, key: str, local: LocalFile, sha: str, version: str) -> None:
        """Remember that `local` holds content `sha` of item `version`, synced now."""
        stamp = (local.size, local.mtime_ns, version, int(self._clock()))
        self.state.put(key, SyncRecord(local.path, sha, *stamp))

    def _post(self, decision: Decision, what: tuple, content: RoomContent, out: list) -> None:
        """Sign a version or tombstone; an ItemError is logged once and changes nothing."""
        key, local, sha, record = what
        try:
            if decision.action == "delete":
                fields = tombstone_fields(record.path, decision.base)
            else:
                fields = version_fields(local.path, (sha, local.size, local.exec), decision.base)
            signed = content.post(self.room_id, FILE_VERSION, fields)
        except (ItemError, FileVersionError) as error:
            self._warn_once((key, decision.action, sha), "can't post %s: %s", key, error)
            return
        out.append(signed)
        if decision.action == "delete":
            self.state.drop(key)
        else:
            self._record(key, local, sha, signed.hash)

    def post_delete(self, key: str, content: RoomContent, entry: ManifestEntry | None) -> list:
        """Delete a recorded file (`entry`: its manifest entry), then drop its record; empty if it
        couldn't be posted. The caller holds `lock` and saves the record."""
        record = self.state.get(key)
        posted: list[SignedRecord] = []
        what = (key, None, record.sha256, record)
        self._post(Decision("delete", replaces(record, entry)), what, content, posted)
        return posted

    def _warn_once(self, token: tuple, message: str, *args: object) -> None:
        """Log a warning the first time `token` is seen."""
        if token not in self._warned:
            self._warned.add(token)
            log.warning(message, *args)

    def manifest(self, content: RoomContent) -> dict[str, ManifestEntry]:
        """What the room holds now, by path key."""
        return build_manifest(self._versions(content))

    def _versions(self, content: RoomContent) -> list[FileVersion]:
        """Every accepted file version, old ones included."""
        return accepted_versions(content.accepted(self.room_id, FILE_VERSION))

    def view(self, content: RoomContent) -> tuple[dict[str, ManifestEntry], dict[str, SyncRecord]]:
        """What the room holds and our records, for showing. Needs no lock, so a list never waits
        for a scan or a copy. A file just posted may show as not synced for a moment."""
        manifest = self.manifest(content)
        return manifest, self.state.snapshot()  # right after the items, so they rarely disagree

    def rows(self, content: RoomContent) -> list[FileRow]:
        """The files the room holds (deleted ones left out), sorted by key. Needs no lock."""
        return file_rows(*self.view(content), self.brake.held.keys)

    def retired_copies(self, content: RoomContent) -> frozenset[str]:
        """Keys of conflict copies we hold that the room no longer has (see `retired_keys`)."""
        return retired_keys(self.state.snapshot(), lambda: self._versions(content))

    def record_placed(self, version: FileVersion, st: os.stat_result) -> None:
        """Record that U23 placed `version` on disk as `st`. The caller holds `lock`."""
        if version.sha256 is None:
            raise ValueError("can't record a placed tombstone")
        self._hashes.forget(version.key)
        admission = self._admission()
        # Unrecorded when we can't say whose it is: the next scan adopts it.
        if admission is None or not self._claim(folder_identity(self.folder), admission, None):
            return
        self.state.put(
            version.key,
            SyncRecord(
                version.path,
                version.sha256,
                st.st_size,
                st.st_mtime_ns,
                version.item,
                int(self._clock()),
            ),
        )
        self.state.save()

    def record_removed(self, key: str) -> None:
        """Forget a path U23 removed from disk. The caller holds `lock`."""
        self._hashes.forget(key)
        self.state.drop(key)
        self.state.save()

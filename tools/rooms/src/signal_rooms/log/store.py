"""The room log on disk: one file per signed entry, plus an in-memory parent index.

Every validly signed entry of the room is kept, forks' losers and orphans included. Which entries
count, and in what order, is for the order and rules units (U07, U08), not for the store.
"""

import json
import logging
import re
import threading
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal

from signal_rooms.log.entries import EntryError, validate_entry
from signal_rooms.log.record_api import LOG_KIND, VerifiedRecord, VerifyRecord
from signal_rooms.owner_only import write_json_atomic
from signal_rooms.store import require_folder

logger = logging.getLogger(__name__)

ENTRY_FILE = re.compile(r"[0-9a-f]{64}\.json")
# Indent can grow a 64 KiB record; the verifier enforces the real cap.
MAX_ENTRY_FILE_BYTES = 128 * 1024


class LogStoreError(ValueError):
    """A record the log refuses to store."""


class LogStore:
    """All entries of one room, keyed by hash, with a parent index."""

    def __init__(self, log_dir: Path, room_id: str, verify: VerifyRecord) -> None:
        """Remember where entries live; nothing is read or created until `load` or `add`."""
        self._dir = log_dir
        self._room_id = room_id
        self._verify = verify
        self._lock = threading.Lock()
        self._records: dict[str, VerifiedRecord] = {}
        self._children: dict[str, set[str]] = defaultdict(set)

    def _check(self, record: Mapping[str, Any]) -> VerifiedRecord:
        """Verify signature, kind, entry shape and room; return the verified record."""
        try:
            verified = self._verify(record)
        except ValueError as error:
            raise LogStoreError(f"bad record: {error}") from error
        if verified.kind != LOG_KIND:
            raise LogStoreError(f"record is a {verified.kind}, expected {LOG_KIND}")
        try:
            body = validate_entry(verified.body)
        except EntryError as error:
            raise LogStoreError(str(error)) from error
        if not ENTRY_FILE.fullmatch(f"{verified.hash}.json"):
            raise LogStoreError("record hash isn't a plain sha256 hex")
        # A create entry's hash is the room id; every other entry names its room.
        room = verified.hash if body["op"] == "create" else body["room"]
        if room != self._room_id:
            raise LogStoreError(f"entry belongs to room {room}, not {self._room_id}")
        return verified

    def _index(self, verified: VerifiedRecord) -> None:
        """Put an entry in the maps. Callers hold the lock."""
        self._records[verified.hash] = verified
        parent = verified.body["parent"]
        if parent is not None:
            self._children[parent].add(verified.hash)

    def add(self, record: Mapping[str, Any]) -> Literal["added", "duplicate"]:
        """Check and store one entry (orphans and forks included).

        Raises:
            LogStoreError: bad signature, kind, shape or room; nothing is written.
            OSError: the file couldn't be written (FolderGone: the log folder is missing).
        """
        verified = self._check(record)
        with self._lock:
            if verified.hash in self._records:
                return "duplicate"
            if self._records:  # we had files here, so never recreate the folder
                require_folder(self._dir)
            path = self._dir / f"{verified.hash}.json"
            write_json_atomic(path, verified.to_json(), owner_only=False)
            self._index(verified)
        return "added"

    def _load_file(self, path: Path) -> None:
        """Index one entry file; raise (LogStoreError, ValueError or OSError) to skip it."""
        if path.stat().st_size > MAX_ENTRY_FILE_BYTES:
            raise LogStoreError("file is too big")
        verified = self._check(json.loads(path.read_text(encoding="utf-8")))
        if verified.hash != path.stem:
            raise LogStoreError("file name isn't the entry's hash")
        with self._lock:
            self._index(verified)

    def load(self) -> list[str]:
        """Read every entry file; return "name: reason" for each one skipped (never deleted)."""
        skipped: list[str] = []
        if not self._dir.is_dir():
            return skipped
        for path in sorted(self._dir.iterdir()):
            if not ENTRY_FILE.fullmatch(path.name):
                continue  # temp files and strangers
            try:
                self._load_file(path)
            except (ValueError, OSError, RecursionError) as error:  # JSON errors are ValueError
                logger.warning("skipping log file %s: %s", path.name, error)
                skipped.append(f"{path.name}: {error}")
        return skipped

    def get(self, entry_hash: str) -> VerifiedRecord | None:
        """The entry with this hash, or None."""
        with self._lock:
            return self._records.get(entry_hash)

    def hashes(self) -> list[str]:
        """Every stored entry hash, sorted."""
        with self._lock:
            return sorted(self._records)

    def children(self, entry_hash: str) -> list[str]:
        """Hashes of stored entries whose parent is `entry_hash`, sorted."""
        with self._lock:
            return sorted(self._children.get(entry_hash, ()))

    def heads(self) -> list[str]:
        """Stored entries with no stored child, sorted (what sync calls "heads")."""
        with self._lock:
            return sorted(h for h in self._records if not self._children.get(h))

    def missing(self) -> list[str]:
        """Parents some entry names that aren't stored, sorted (what to ask other members for)."""
        with self._lock:
            return sorted(p for p in self._children if p not in self._records)

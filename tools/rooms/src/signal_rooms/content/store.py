"""Content items on disk: one `<hash>.json` bundle per signed item, plus the in-memory index.

Part of content/. The store keeps what it is told to keep (valid, room-matching, signed items);
whether an item counts is the judge's call (judge.py, room_items.py).
"""

import json
import logging
import re
import threading
from pathlib import Path
from typing import Any, Literal

from signal_rooms.content.chains import ItemIndex
from signal_rooms.content.item import ItemError, item_bundle, open_bundle
from signal_rooms.owner_only import write_json_atomic
from signal_rooms.signing import SignedRecord
from signal_rooms.store import require_folder

logger = logging.getLogger(__name__)

ITEM_FILE = re.compile(r"[0-9a-f]{64}\.json")
# A 64 KiB canonical record can grow ~64x as indented, ASCII-escaped JSON (deep, tiny nesting);
# the verifier enforces the real cap, this only stops a huge stray file being read.
MAX_ITEM_FILE_BYTES = 64 * 64 * 1024


class ContentStoreError(ValueError):
    """A record the store refuses to keep."""


class ContentStore:
    """All stored items of one room."""

    def __init__(self, items_dir: Path, room_id: str) -> None:
        """Remember where items live; nothing is read or created until `load` or `add`."""
        self._dir = items_dir
        self._room_id = room_id
        self._lock = threading.Lock()
        self.index = ItemIndex()
        # Items whose file we have read or written. A file `load` skipped isn't one, so a good
        # copy overwrites it. Not `index`: the caller indexes an item before it calls `add`.
        self._on_disk: set[str] = set()
        self._fields: dict[str, dict] = {}  # type fields by item hash (stubs have none)

    def _open(self, bundle: object) -> tuple[SignedRecord, dict | None]:
        """Verify a bundle (record, and fields if present) and that it names this room."""
        try:
            record, fields = open_bundle(bundle)
        except ItemError as error:
            raise ContentStoreError(f"bad item: {error}") from error
        if record.body["room"] != self._room_id:
            raise ContentStoreError("item belongs to another room")
        return record, fields

    def add(self, bundle: object) -> Literal["added", "duplicate"]:
        """Check and keep one item; a bundle without `fields` keeps only the signed stub.

        A duplicate that brings fields the stored copy lacks fills them in. Another valid
        signature over the same body is a duplicate: the signature held first stays.

        Raises:
            ContentStoreError: bad signature, shape, fields or room; nothing is written.
            OSError: the file couldn't be written (FolderGone: the items folder is missing).
        """
        record, fields = self._open(bundle)
        path = self._dir / f"{record.hash}.json"
        with self._lock:
            known = record.hash in self._on_disk
            if not known or (fields is not None and record.hash not in self._fields):
                # Never swap a held signature for the newcomer's: installs would trade them.
                held = self.index.get(record.hash) or record
                # Before the first item only the log folder above must exist.
                require_folder(self._dir if self._on_disk else self._dir.parent)
                write_json_atomic(path, item_bundle(held, fields), owner_only=False)
                self._on_disk.add(record.hash)
            if fields is not None:
                self._fields[record.hash] = fields
            self.index.add(record)  # a no-op if the caller already indexed it
        return "duplicate" if known else "added"

    def load(self) -> list[str]:
        """Read every item file; return "name: reason" for each one skipped (never deleted)."""
        skipped: list[str] = []
        if not self._dir.is_dir():
            return skipped
        for path in sorted(self._dir.iterdir()):
            if not ITEM_FILE.fullmatch(path.name):
                continue  # temp files and strangers
            try:
                self._load_file(path)
            except (ValueError, OSError, RecursionError) as error:
                logger.warning("skipping item file %s: %s", path.name, error)
                skipped.append(f"{path.name}: {error}")
        return skipped

    def _load_file(self, path: Path) -> None:
        if path.stat().st_size > MAX_ITEM_FILE_BYTES:
            raise ContentStoreError("file is too big")
        record, fields = self._open(json.loads(path.read_text(encoding="utf-8")))
        if record.hash != path.stem:
            raise ContentStoreError("file name isn't the item's hash")
        with self._lock:
            self.index.add(record)
            self._on_disk.add(record.hash)
            if fields is not None:
                self._fields[record.hash] = fields

    def get(self, item_hash: str) -> SignedRecord | None:
        """The item with this hash, or None."""
        return self.index.get(item_hash)

    def remove(self, item_hash: str) -> None:
        """Forget an item and delete its file (a receiver no longer needs it)."""
        with self._lock:
            self.index.discard(item_hash)
            self._on_disk.discard(item_hash)
            self._fields.pop(item_hash, None)
            (self._dir / f"{item_hash}.json").unlink(missing_ok=True)

    def fields(self, item_hash: str) -> dict | None:
        """The item's type fields, or None for a stub."""
        return self._fields.get(item_hash)

    def after(self, author: str, aseq: int, limit: int) -> list[dict[str, Any]]:
        """Up to `limit` bundles of the author's items past `aseq`, ascending (`want_items`).

        A stub is served as a stub: the record alone, with no fields.
        """
        own = self.index.of_author(author, aseq + 1)[:limit]
        return [item_bundle(r, self._fields.get(r.hash)) for r in own]

    def heads(self) -> list[dict[str, Any]]:
        """`{author, aseq, hash}` of each author's last item (for `heads` and `notify`)."""
        lasts = (self.index.last_of(a) for a in self.index.authors())
        return [{"author": r.author, "aseq": r.body["aseq"], "hash": r.hash} for r in lasts if r]

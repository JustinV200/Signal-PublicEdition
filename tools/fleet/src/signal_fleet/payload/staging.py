"""Where the new PC keeps what arrived until it's placed: tools/fleet/.state/arrived/<id>/.

A file is named by its key (files/ab/<key>), so no received name ever becomes a path and a new
listing moves nothing. A blob is whole or absent: it's written beside its name, checked against
the sender's SHA-256, flushed and renamed.
"""

import hashlib
import json
import os
from pathlib import Path
from typing import BinaryIO

from signal_fleet.link.wire import decode, encode
from signal_fleet.move import Entry, Listing
from signal_fleet.paths import FleetPaths, move_file, save_json
from signal_fleet.payload.longpath import native
from signal_fleet.payload.names import check_names

_CHUNK = 1 << 20
_HASH_BYTES = 32


def private_folder(folder: Path) -> Path:
    """Make `folder` for the owner only (Windows keeps the profile's own rights)."""
    folder.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        folder.chmod(0o700)
    return folder


def create_private(path: Path | str) -> int:
    """Open a new or emptied file only the owner can read."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
    return os.open(native(path), flags, 0o600)


class Staging:
    """One migration's arrived files, bundles and listing."""

    def __init__(self, paths: FleetPaths, migration: str) -> None:
        self.migration = migration
        self.root = paths.staging(migration)

    def blob(self, key: str) -> Path:
        return self.root / "files" / key[:2] / key

    def bundle(self, n: int) -> Path:
        return self.root / "bundles" / f"{n}.bundle"

    def save_listing(self, listing: Listing) -> None:
        """Keep the listing and drop blobs it no longer names.

        Raises:
            Refused: a name in it could leave its place.
        """
        check_names(listing)
        private_folder(self.root)
        save_json(self.root / "listing.json", encode(listing))
        listed = {entry.key for entry in listing.entries}
        for blob in self.root.glob("files/*/*"):
            if blob.name not in listed:
                blob.unlink()

    def load_listing(self) -> Listing | None:
        """The listing last saved, or None."""
        try:
            text = (self.root / "listing.json").read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        return decode(Listing, json.loads(text))

    def received(self) -> dict[str, dict]:
        """key -> {size, mtime_ns, sha256} of every blob received whole."""
        have = {}
        try:
            text = (self.root / "have.jsonl").read_text(encoding="utf-8")
        except FileNotFoundError:
            return have
        for line in text.split("\n"):
            try:
                record = json.loads(line)
                have[record["key"]] = record
            except (ValueError, KeyError, TypeError):
                continue  # an empty line, or one cut off by a crash: that file is sent again
        return have

    def missing(self, listing: Listing) -> list[str]:
        """The keys of the files that aren't here as the listing describes them."""
        have = self.received()
        lacking = []
        for entry in listing.entries:
            record = have.get(entry.key)
            same = record and (record["size"], record["mtime_ns"]) == (entry.size, entry.mtime_ns)
            if not (same and os.path.isfile(native(self.blob(entry.key)))):
                lacking.append(entry.key)
        return lacking

    def store(self, entry: Entry, body: BinaryIO) -> bool:
        """Take `entry.size` bytes and their SHA-256 from `body`; False: damaged.

        Raises:
            OSError: the disk is full.
        """
        digest = self._receive(self.blob(entry.key), body, entry.size)
        if digest is None:
            return False
        record = {
            "key": entry.key,
            "size": entry.size,
            "mtime_ns": entry.mtime_ns,
            "sha256": digest,
        }
        with open(self.root / "have.jsonl", "a", encoding="utf-8", newline="\n") as file:
            # The leading newline ends a line a crash may have cut off.
            file.write("\n" + json.dumps(record))
            file.flush()
            os.fsync(file.fileno())
        return True

    def store_bundle(self, n: int, body: BinaryIO, size: int) -> bool:
        """The same for the bundle of the listing's n-th repository."""
        whole = self._receive(self.bundle(n), body, size) is not None
        if not whole:
            # An earlier round's bundle must not pass for this one: the move stops instead.
            self.bundle(n).unlink(missing_ok=True)
        return whole

    def _receive(self, target: Path, body: BinaryIO, size: int) -> str | None:
        private_folder(self.root)
        private_folder(target.parent)
        part = target.with_name(target.name + ".part")
        digest = hashlib.sha256()
        left = size
        with os.fdopen(create_private(part), "wb") as file:
            while left and (chunk := body.read(min(_CHUNK, left))):
                left -= len(chunk)
                digest.update(chunk)
                file.write(chunk)
            file.flush()
            os.fsync(file.fileno())
        if left or body.read(_HASH_BYTES) != digest.digest():
            os.unlink(native(part))
            return None
        move_file(Path(native(part)), Path(native(target)))
        return digest.hexdigest()

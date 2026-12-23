"""Read a room file safely: no links, same file as we checked, hashed in chunks.

Part of files/. U23 serves chunks through `open_regular`; the scanner hashes with `hash_stable`.
"""

import hashlib
import os
import stat
from pathlib import Path
from typing import BinaryIO

from signal_rooms.files.room_paths import FilePathError, is_link_or_reparse, safe_room_path
from signal_rooms.files.sync_state import SyncRecord
from signal_rooms.files.walk import LocalFile

HASH_CHUNK = 1 << 20


def open_regular(room_folder: Path, rel: str) -> BinaryIO:
    """Open room file `rel` for reading, refusing links and swapped-in files.

    Every part of the path is checked (`safe_room_path`), not just the last one.

    Raises:
        FilePathError: a bad path, a link or reparse point on the way, not a regular file, or
            replaced while opening.
        OSError: it can't be opened.
    """
    path = safe_room_path(room_folder, rel)
    before = os.lstat(path)
    if is_link_or_reparse(before):
        raise FilePathError("that file is a link")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    handle = os.fdopen(os.open(path, flags), "rb")
    after = os.fstat(handle.fileno())
    same = not (before.st_ino and after.st_ino) or before.st_ino == after.st_ino
    if not stat.S_ISREG(after.st_mode) or not same:
        handle.close()
        raise FilePathError("that file isn't a plain regular file")
    return handle


def _unchanged(st: os.stat_result, seen: LocalFile) -> bool:
    """True when size and mtime still match the scan."""
    return st.st_size == seen.size and st.st_mtime_ns == seen.mtime_ns


def hash_stable(room_folder: Path, seen: LocalFile) -> str | None:
    """The sha256 hex of the file, or None when it changed against `seen` while we read.

    A huge file is read once per change; the caller caches the result.

    Raises:
        OSError, FilePathError: the file is unreadable or isn't a plain file.
    """
    digest, total = hashlib.sha256(), 0
    with open_regular(room_folder, seen.path) as handle:
        if not _unchanged(os.fstat(handle.fileno()), seen):
            return None
        while chunk := handle.read(HASH_CHUNK):
            digest.update(chunk)
            total += len(chunk)
        if total != seen.size or not _unchanged(os.fstat(handle.fileno()), seen):
            return None
    return digest.hexdigest()


class HashCache:
    """A scanned file's sha256, read from disk once per change."""

    def __init__(self) -> None:
        self._hashed: dict[str, tuple[int, int, str]] = {}

    def sha(self, folder: Path, local: LocalFile, record: SyncRecord | None) -> str | None:
        """From the record or cache when size and mtime match, else hashed. None when the file
        changed while it was read.

        Raises:
            OSError, FilePathError: the file is unreadable or isn't a plain file.
        """
        stamp = (local.size, local.mtime_ns)
        if record and (record.size, record.mtime_ns) == stamp:
            return record.sha256
        cached = self._hashed.get(local.key)
        if cached and cached[:2] == stamp:
            return cached[2]
        sha = hash_stable(folder, local)
        if sha is not None:
            self._hashed[local.key] = (*stamp, sha)
        return sha

    def forget(self, key: str | None = None) -> None:
        """Drop one path key's hash, or all of them."""
        if key is None:
            self._hashed.clear()
        else:
            self._hashed.pop(key, None)

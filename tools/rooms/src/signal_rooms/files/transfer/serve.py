"""The serve side of file transfer: answer `chunk` frames from files we posted or placed.

Part of files/transfer. LOCK ORDER: sync handlers run under the room's lock, and the scanner takes
`FileSync.lock` and then the room's lock. So the chunk handler must never take `FileSync.lock`. It
reads a `ServeIndex` that the transfer thread rebuilds every tick (under `FileSync.lock`); the
index has its own leaf lock, never held while another lock is taken.
"""

import base64
import os
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from signal_rooms.files.reading import open_regular
from signal_rooms.files.room_paths import FilePathError
from signal_rooms.files.sync_state import SyncRecord
from signal_rooms.sync import PeerKind, Registration, Sender
from signal_rooms.wire import Request

NOT_HELD = "this member doesn't have that file"
PAST_END = "that range is past the end of the file"


@dataclass(frozen=True)
class Held:
    """A file in the sync record as we last posted or placed it."""

    path: str
    size: int
    mtime_ns: int


class ServeIndex:
    """Per room: sha256 -> the files we hold with that content. Thread-safe."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rooms: dict[str, tuple[Path, dict[str, tuple[Held, ...]]]] = {}

    def refresh(
        self, room_id: str, folder: Path, records: Sequence[tuple[str, SyncRecord]]
    ) -> None:
        """Replace the room's index with what `records` (the sync record's items) hold."""
        by_sha: dict[str, list[Held]] = {}
        for _key, record in records:
            by_sha.setdefault(record.sha256, []).append(
                Held(record.path, record.size, record.mtime_ns)
            )
        built = {sha: tuple(held) for sha, held in by_sha.items()}
        with self._lock:
            self._rooms[room_id] = (folder, built)

    def drop(self, room_id: str) -> None:
        """Forget a room (we can no longer serve it)."""
        with self._lock:
            self._rooms.pop(room_id, None)

    def find(self, room_id: str, sha256: str) -> tuple[Path, tuple[Held, ...]] | None:
        """The room folder and the files holding `sha256`, or None."""
        with self._lock:
            folder, by_sha = self._rooms.get(room_id, (None, {}))
            held = by_sha.get(sha256)
        return (folder, held) if folder is not None and held else None


def read_chunk(folder: Path, held: Held, offset: int, length: int) -> bytes | None:
    """Up to `length` bytes at `offset`, or None when the file isn't what the record says.

    Reads through `open_regular` (no links on the way); a file edited since it was recorded
    (size or mtime differ) is never served.
    """
    try:
        with open_regular(folder, held.path) as handle:
            st = os.fstat(handle.fileno())
            if (st.st_size, st.st_mtime_ns) != (held.size, held.mtime_ns):
                return None
            handle.seek(offset)
            return handle.read(length)
    except (FilePathError, OSError):
        return None


def chunk_handler(index: ServeIndex) -> Callable[[Request, Sender], dict]:
    """The `chunk` frame handler: ValueError (an error reply, not an offense) when we can't serve.

    Never touches `FileSync` (see the module's lock order rule).
    """

    def handle(request: Request, sender: Sender) -> dict:
        body = request.body
        found = index.find(request.room or "", body["sha256"])
        if found is None:
            raise ValueError(NOT_HELD)
        folder, helds = found
        offset, length = body["offset"], body["length"]
        if offset + length > helds[0].size:
            raise ValueError(PAST_END)  # an honest error, never a short read
        for held in helds:
            data = read_chunk(folder, held, offset, length)
            # A short read means the file changed under us: try the next copy.
            if data is not None and len(data) == length:
                encoded = base64.b64encode(data).decode("ascii")
                return {"sha256": body["sha256"], "offset": offset, "data": encoded}
        raise ValueError(NOT_HELD)

    return handle


def chunk_registration(index: ServeIndex) -> Registration:
    """Members who have shared files (both sides) may ask for chunks of content frames."""
    return Registration(
        chunk_handler(index), frozenset({PeerKind.MEMBER}), content=True, min_mode="files"
    )

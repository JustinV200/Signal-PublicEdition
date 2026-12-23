"""The bodies of file and bundle requests: key, bytes, SHA-256, read as they're sent."""

import hashlib
import os
from collections.abc import Iterator
from pathlib import Path

from signal_fleet.link.routes import HASH_BYTES, KEY_BYTES, MAX_FILES
from signal_fleet.move import Entry

BATCH_BYTES = 64 << 20
CHUNK = 1 << 20


def batches(entries: list[Entry]) -> Iterator[list[Entry]]:
    """At most 256 files or 64 MB a request, or one bigger file alone."""
    batch: list[Entry] = []
    size = 0
    for entry in entries:
        if batch and (len(batch) == MAX_FILES or size + entry.size > BATCH_BYTES):
            yield batch
            batch, size = [], 0
        batch.append(entry)
        size += entry.size
    if batch:
        yield batch


def framed_length(sizes: list[int]) -> int:
    """The Content-Length of a request holding files of these sizes."""
    return sum(KEY_BYTES + size + HASH_BYTES for size in sizes)


def framed(key: str, path: Path, size: int, mtime_ns: int | None = None) -> Iterator[bytes]:
    """One file as it goes on the wire, always exactly `size` bytes long.

    A file that can't be read, or isn't as listed, is filled up and followed by a zero hash,
    which the receiver takes as damaged. `mtime_ns` None: only the size is checked.
    """
    yield bytes.fromhex(key)
    digest = hashlib.sha256()
    sent = 0
    unchanged = False
    try:
        with open(path, "rb") as file:
            while sent < size and (chunk := file.read(min(CHUNK, size - sent))):
                digest.update(chunk)
                sent += len(chunk)
                yield chunk
            now = os.fstat(file.fileno())
            unchanged = sent == size == now.st_size and mtime_ns in (None, now.st_mtime_ns)
    except OSError:
        pass  # said by the zero hash
    while sent < size:
        filler = bytes(min(CHUNK, size - sent))
        sent += len(filler)
        yield filler
    yield digest.digest() if unchanged else bytes(HASH_BYTES)

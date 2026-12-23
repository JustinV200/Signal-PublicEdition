"""SHA-256 of a model file off the event loop, stoppable, with a time limit."""

import asyncio
import hashlib
import threading
from pathlib import Path

from claude_sessions.models.pins.found import CantCheck

CHUNK_BYTES = 4 * 1024 * 1024
# The measured worst case was about four minutes for one model.
HASH_TIMEOUT_S = 600


async def sha256_of(file: Path) -> str:
    """The file's hash. Cancelling this (the agent stopped) stops the thread too.

    Raises:
        CantCheck: It can't be read, changed while being read, or took too long.
    """
    stop = threading.Event()
    try:
        return await asyncio.wait_for(asyncio.to_thread(_hash, file, stop), HASH_TIMEOUT_S)
    except (OSError, TimeoutError) as error:
        raise CantCheck() from error
    finally:
        stop.set()


def _hash(file: Path, stop: threading.Event) -> str:
    digest = hashlib.sha256()
    before = file.stat()
    with file.open("rb") as handle:
        while chunk := handle.read(CHUNK_BYTES):
            if stop.is_set():
                return ""  # Nobody is waiting any more.
            digest.update(chunk)
    after = file.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise CantCheck()
    return digest.hexdigest()

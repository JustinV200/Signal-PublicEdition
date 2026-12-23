"""A waiting file's bytes from the daemon, chunk by chunk, checked against its hash.

Part of rooms/actions/asking/code_sharing. The review and the download both read through here.
No page read asks this route, so its reply is checked here, and no `RoomReads` keeps it: that
would hold the whole file in memory.
"""

import base64
import hashlib
from collections.abc import AsyncIterator
from dataclasses import dataclass

from signal_console.rooms import RoomsError, RoomsService, is_hex
from signal_console.rooms.errors import daemon_error

CONTENT = "/code/share/content"
# The daemon's largest chunk; also the largest file handed to the page as text.
CHUNK_BYTES = 512 * 1024
CHANGED_WORDS = "That isn't the file you looked at. Look again."


@dataclass(frozen=True)
class Chunk:
    """One reply: its bytes, where they start, and the whole file's size and hash."""

    data: bytes
    offset: int
    size: int
    sha256: str


@dataclass(frozen=True)
class SharedFile:
    """Which waiting file: the service to ask, its room and its share id."""

    service: RoomsService
    room: str | None
    share: str

    async def read(self, offset: int, length: int = CHUNK_BYTES) -> Chunk:
        """Up to `length` bytes of the frozen copy from `offset`.

        Raises:
            RoomsError: The read failed, or the reply isn't whole.
        """
        body = {"room": self.room, "id": self.share, "offset": offset, "length": length}
        reply = await self.service.client.read(CONTENT, body)
        data, start, size = reply.get("data"), reply.get("offset"), reply.get("size")
        sha256 = reply.get("sha256")
        is_whole = isinstance(data, str) and type(start) is int and type(size) is int
        if not is_whole or size < 0 or not is_hex(sha256, 64):
            raise daemon_error()
        try:
            return Chunk(base64.b64decode(data, validate=True), start, size, sha256)
        except ValueError:
            raise daemon_error() from None

    async def chunks(self) -> AsyncIterator[Chunk]:
        """The whole frozen copy in order. The last chunk is handed out only once the hash of
        everything matches, so whoever has every chunk has exactly the file.

        Raises:
            RoomsError: A read failed, or `changed_meanwhile` when the size, hash or bytes
                differ.
        """
        digest = hashlib.sha256()
        offset = 0
        first: Chunk | None = None
        while True:
            chunk = await self.read(offset)
            first = first or chunk
            if (chunk.offset, chunk.size, chunk.sha256) != (offset, first.size, first.sha256):
                raise changed()
            digest.update(chunk.data)
            offset += len(chunk.data)
            is_last = offset >= first.size
            is_short = not chunk.data and not is_last
            is_wrong = is_last and (offset != first.size or digest.hexdigest() != first.sha256)
            if is_short or is_wrong:
                raise changed()
            yield chunk
            if is_last:
                return


def changed() -> RoomsError:
    """The daemon's bytes don't add up to the file it described."""
    return RoomsError(409, "changed_meanwhile", CHANGED_WORDS)

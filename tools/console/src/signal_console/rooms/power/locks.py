"""One lock per room and setting, and the time limit on reads made while holding one.

Whoever reads, merges and writes a setting holds its lock, so two clicks never undo each
other. Nobody holds one while a dialog is up, and whoever holds one never takes a second.
"""

import asyncio
from collections import defaultdict
from collections.abc import Awaitable

from signal_console.rooms.errors import RoomsError

# Short, so a take-back never waits long behind another action.
READ_UNDER_LOCK_S = 5.0
# `code` busy means nothing was sent (unlike daemon_timeout).
SLOW_WORDS = "The rooms daemon is slow right now, so nothing was changed. Try again in a moment."


class RoomLocks:
    """The setting locks, shared by the gate and the plain writes."""

    def __init__(self) -> None:
        self._locks: defaultdict[tuple[str, str], asyncio.Lock] = defaultdict(asyncio.Lock)

    def of(self, room: str, path: str) -> asyncio.Lock:
        """The lock for the setting that the daemon write `path` changes in `room`."""
        return self._locks[room, path]


def slow() -> RoomsError:
    """The 409 `busy` to raise when a read before a write took too long."""
    return RoomsError(409, "busy", SLOW_WORDS)


async def read_under_lock[T](reading: Awaitable[T], limit_s: float | None = None) -> T:
    """Await `reading`, at most `limit_s` seconds (READ_UNDER_LOCK_S by default).

    Raises:
        RoomsError: 409 `busy` when it ran out of time; whatever `reading` raises.
    """
    try:
        async with asyncio.timeout(READ_UNDER_LOCK_S if limit_s is None else limit_s):
            return await reading
    except TimeoutError:
        raise slow() from None

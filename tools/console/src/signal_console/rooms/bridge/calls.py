"""The bridge's daemon reads: a time limit each, and one log line per problem.

Part of rooms/bridge. Only a daemon that can't be talked to, a room that is gone and the codes
a caller asks for come out as errors; any other failure gives None, so the other calls go on.
"""

import asyncio
import logging
from collections.abc import Mapping
from typing import Any

from signal_console.rooms import RoomsClient, RoomsError
from signal_console.rooms.errors import daemon_timeout
from signal_console.rooms.log_once import LogOnce

# Far below the client's own limits: a tick has to end.
CALL_LIMIT_S = 5.0

log = logging.getLogger(__name__)


class Calls:
    """Reads through the rooms client.

    Attributes:
        answered: Set when the daemon answers a call, even with a refusal. The bridge clears
            it each tick.
    """

    def __init__(self, client: RoomsClient) -> None:
        self._client = client
        self.answered = False
        # Per (path, room), so one room's trouble isn't forgotten when another room works.
        self._troubles: dict[tuple[str, str | None], LogOnce] = {}

    async def read(
        self, path: str, body: Mapping[str, Any] | None = None, *, raising: tuple[str, ...] = ()
    ) -> dict[str, Any] | None:
        """The reply of `path`, or None for a missing route or any other ordinary failure.

        Args:
            path: The daemon route.
            body: Its fields; `room` when it is about one room.
            raising: More error codes to raise instead of returning None.

        Raises:
            RoomsError: `daemon_down`, `daemon_timeout`, `no_room`, or a code in `raising`.
        """
        trouble = self._trouble((path, (body or {}).get("room")))
        try:
            async with asyncio.timeout(CALL_LIMIT_S):
                reply = await self._client.read(path, body)
        except TimeoutError:
            # Only the path and the code are ever logged: daemon words can quote members.
            trouble.warn(f"rooms bridge {path}: daemon_timeout")
            raise daemon_timeout() from None
        except RoomsError as error:
            if error.is_down:
                raise
            if error.code == "not_built":
                return None
            self.answered = True
            if error.code == "no_room" or error.code in raising:
                raise
            trouble.warn(f"rooms bridge {path}: {error.code}")
            return None
        self.answered = True
        trouble.clear()
        return reply

    def _trouble(self, key: tuple[str, str | None]) -> LogOnce:
        return self._troubles.setdefault(key, LogOnce(log))

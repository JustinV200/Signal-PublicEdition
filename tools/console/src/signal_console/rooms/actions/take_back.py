"""Turning something off: no dialog and no read, so it always goes out.

Part of rooms/actions.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.rooms.actions.model import Call


async def take_back(call: Call, path: str, body: Mapping[str, Any]) -> dict[str, Any]:
    """Send a turn-off to `path`, under its setting's lock and reading nothing first.

    The lock keeps a read, merge and write of the same setting from putting back what this
    takes away; a dialog holds no lock, so this never waits for one. `body["room"]` is required.

    Raises:
        NoAnswer: The reply was lost, so it may have happened.
        RoomsError: Nothing changed.
    """
    async with call.service.locks.of(body["room"], path):
        return await call.write(path, body)

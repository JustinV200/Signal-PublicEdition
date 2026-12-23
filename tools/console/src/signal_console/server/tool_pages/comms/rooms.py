"""The Rooms page's data: the room list as `view`, this install's links as `advanced`."""

from typing import Any

from signal_console.rooms import RoomsService
from signal_console.rooms.reads import read_advanced, read_listing
from signal_console.server.tool_pages.frame import ProviderContext, ToolReadError


def _service(ctx: ProviderContext) -> RoomsService:
    if ctx.rooms is None:
        raise ToolReadError("rooms aren't set up in this console")
    return ctx.rooms


class RoomsProvider:
    """Provides the rooms page."""

    tool = "rooms"

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """RoomsListing, the same as `GET /api/rooms` (RoomsError when it can't be read)."""
        return await read_listing(_service(ctx))

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """RoomsAdvanced (RoomsError when /status fails)."""
        return await read_advanced(_service(ctx))


PROVIDER = RoomsProvider()

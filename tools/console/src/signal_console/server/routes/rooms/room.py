"""The room list, one room's detail and its threads.

`GET /api/rooms`, `GET /api/rooms/{room}?parts=` and `GET /api/rooms/{room}/thread`.
"""

from typing import Any

from aiohttp import web

from signal_console.rooms import RoomsService, bad_request
from signal_console.rooms.reads import (
    PART_NAMES,
    ExtraLimits,
    RoomReads,
    part_readers,
    read_head,
    read_listing,
    read_thread,
    together,
)
from signal_console.server.routes.registry import REMOTE, RouteSpec
from signal_console.server.routes.rooms.common import room_of, rooms_route, service_of
from signal_console.server.tool_pages import read_part


def asked_parts(request: web.Request) -> list[str]:
    """The parts in `?parts=` but `head` (which always comes), each once.

    Raises:
        RoomsError: `bad_request`, for a name that isn't a part.
    """
    asked = request.query.get("parts", "head").split(",")
    if any(name not in PART_NAMES for name in asked):
        raise bad_request(f"parts may hold only: {', '.join(PART_NAMES)}")
    return [name for name in dict.fromkeys(asked) if name != "head"]


@rooms_route
async def get_rooms(request: web.Request) -> web.Response:
    """The list, invites and joins."""
    return web.json_response(await read_listing(service_of(request)))


async def room_reply(service: RoomsService, room: str, names: list[str]) -> dict[str, Any]:
    """The head and the parts `names`; a failed head fails it all, a failed part only itself.

    Raises:
        RoomsError: The head can't be read.
    """
    # Every read but the head's own is limited, so no part can hold the reply up.
    reads = RoomReads(service.client, room).limited(ExtraLimits())
    readers = part_readers(service, reads)
    head, *parts = await together(  # a failed head stops the parts' reads
        read_head(reads), *(read_part(readers[name]) for name in names)
    )
    return {"head": head, **dict(zip(names, parts, strict=True))}


@rooms_route
async def get_room(request: web.Request) -> web.Response:
    """The head and the asked parts."""
    room, names = room_of(request), asked_parts(request)
    return web.json_response(await room_reply(service_of(request), room, names))


@rooms_route
async def get_thread(request: web.Request) -> web.Response:
    """A page of the chat or agent thread."""
    room = room_of(request)
    return web.json_response(await read_thread(service_of(request), room, request.query))


# On the phone door too, with the handlers of server/remote/rooms.py, which trim the replies.
ROUTES = (
    RouteSpec("GET", "/api/rooms", get_rooms, REMOTE),
    RouteSpec("GET", "/api/rooms/{room}", get_room, REMOTE),
    RouteSpec("GET", "/api/rooms/{room}/thread", get_thread, REMOTE),
)

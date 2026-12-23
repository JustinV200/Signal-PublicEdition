"""What the page says it is looking at: the watch lease and the last room opened."""

import logging

from aiohttp import web

from signal_console.rooms import bad_request, is_hex, only_fields
from signal_console.server.routes.registry import LOCAL, REMOTE, RouteSpec
from signal_console.server.routes.rooms.common import (
    ROOM_ID_CHARS,
    read_body,
    room_of,
    rooms_route,
    service_of,
)

log = logging.getLogger(__name__)


@rooms_route
async def post_watch(request: web.Request) -> web.Response:
    """Hold the room's lease, so the bridge follows it closely. No daemon call."""
    room = room_of(request)
    only_fields(await read_body(request), ())
    service_of(request).leases.renew(room)
    return web.json_response({"ok": True})


@rooms_route
async def post_last_open(request: web.Request) -> web.Response:
    """Remember the room to open next time (`{room}`: an id or null)."""
    body = await read_body(request)
    only_fields(body, ("room",))
    room = body.get("room")
    if "room" not in body or (room is not None and not is_hex(room, ROOM_ID_CHARS)):
        raise bad_request("room must be a room id or null")
    service = service_of(request)
    try:
        await service.ui.update(last_room=room)
    except OSError as error:  # only a convenience: the page has nothing to do about it
        log.warning("couldn't save the last room: %s", type(error).__name__)
    service.listing_hold.drop()  # the listing carries lastRoom
    return web.json_response({"ok": True})


ROUTES = (
    RouteSpec("POST", "/api/rooms/{room}/watch", post_watch, REMOTE),  # calls no daemon
    RouteSpec("POST", "/api/rooms/last-open", post_last_open, LOCAL),
)

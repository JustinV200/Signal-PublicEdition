"""What every rooms route shares: the service, the room in the path, the body and the errors.

Not a route module (`ROUTES = ()`).
"""

import functools
import json
from typing import Any

from aiohttp import web

from signal_console.rooms import RoomsError, RoomsService, bad_request, is_hex, no_room
from signal_console.server.routes.json_body import read_json_object
from signal_console.server.routes.registry import Handler
from signal_console.server.routes.tool_pages.common import context_for
from signal_console.server.services import SERVICES_KEY

TOOL = "rooms"
ROOM_ID_CHARS = 64

ROUTES = ()


def service_of(request: web.Request) -> RoomsService:
    """The server's rooms service."""
    return request.app[SERVICES_KEY].rooms


def room_of(request: web.Request) -> str:
    """The {room} in the path.

    Raises:
        RoomsError: `no_room`, for anything but 64 lowercase hex.
    """
    room = request.match_info["room"]
    if not is_hex(room, ROOM_ID_CHARS):
        raise no_room()
    return room


async def read_body(request: web.Request) -> dict[str, Any]:
    """The body as a JSON object, as `read_json_object`.

    Raises:
        RoomsError: `bad_request`, when it isn't one.
        web.HTTPRequestEntityTooLarge: The body is over the app's size limit.
    """
    try:
        return await read_json_object(request)
    except web.HTTPBadRequest as error:
        raise bad_request(json.loads(error.text or "{}")["error"]) from error


def rooms_route(handler: Handler) -> Handler:
    """Answer a RoomsError as its JSON body and status; put it on every rooms handler."""

    @functools.wraps(handler)
    async def handle(request: web.Request) -> web.StreamResponse:
        try:
            return await handler(request)
        except RoomsError as error:
            return web.json_response(error.body(), status=error.status)

    return handle


def record(request: web.Request, kind: str, text: str) -> None:
    """Add a row to the Rooms page's Recent activity."""
    context_for(request, TOOL).activity.record(kind, text)

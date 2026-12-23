"""The single reads: rooms settings, people, tools, join, summary, skill and preview."""

from aiohttp import web

from signal_console.rooms.reads import (
    RoomReads,
    read_join,
    read_people,
    read_preview,
    read_settings,
    read_skill,
    read_summary,
    read_tools,
)
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.rooms.common import (
    read_body,
    room_of,
    rooms_route,
    service_of,
)


def _reads(request: web.Request) -> RoomReads:
    """The reads of the room in the path."""
    room = room_of(request)
    return RoomReads(service_of(request).client, room)


@rooms_route
async def get_settings(request: web.Request) -> web.Response:
    """The rooms-wide settings."""
    return web.json_response(await read_settings(service_of(request)))


@rooms_route
async def get_people(request: web.Request) -> web.Response:
    """Known people, or those who could be invited to `?room=`."""
    service = service_of(request)
    return web.json_response(await read_people(service, request.query.get("room")))


@rooms_route
async def get_tools(request: web.Request) -> web.Response:
    """What the access picks choose from."""
    return web.json_response(await read_tools(service_of(request)))


@rooms_route
async def get_join(request: web.Request) -> web.Response:
    """Where a join stands."""
    return web.json_response(await read_join(_reads(request)))


@rooms_route
async def get_summary(request: web.Request) -> web.Response:
    """What you agree to, `?for=join|opt_in`."""
    return web.json_response(await read_summary(_reads(request), request.query.get("for")))


@rooms_route
async def get_skill(request: web.Request) -> web.Response:
    """The files of the room skill `?name=`."""
    reads = _reads(request)
    review = await read_skill(reads, request.query)
    if review["digest"]:  # only a complete review can be approved afterwards
        shown = service_of(request).shown_skills
        shown.opened(reads.room, review["name"], review["digest"])
    return web.json_response(review)


@rooms_route
async def post_preview(request: web.Request) -> web.Response:
    """What an action would do; it changes nothing."""
    reads = _reads(request)
    return web.json_response(await read_preview(reads, await read_body(request)))


ROUTES = (
    RouteSpec("GET", "/api/rooms/settings", get_settings, LOCAL),
    RouteSpec("GET", "/api/rooms/people", get_people, LOCAL),
    RouteSpec("GET", "/api/rooms/tools", get_tools, LOCAL),
    RouteSpec("GET", "/api/rooms/{room}/join", get_join, LOCAL),
    RouteSpec("GET", "/api/rooms/{room}/summary", get_summary, LOCAL),
    RouteSpec("GET", "/api/rooms/{room}/skill", get_skill, LOCAL),
    RouteSpec("POST", "/api/rooms/{room}/preview", post_preview, LOCAL),
)

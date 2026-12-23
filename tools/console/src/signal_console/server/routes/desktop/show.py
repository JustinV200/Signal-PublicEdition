"""POST /api/desktop/show (door: local): turn the open pages to an agent's chat.

For a shell that brings an open console window forward instead of opening another one.
"""

from aiohttp import web

from signal_console.server.events import new_event_id
from signal_console.server.routes.agents.ids import checked_agent_id
from signal_console.server.routes.json_body import read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY

SHOW_EVENT = "show"


async def show(request: web.Request) -> web.Response:
    """`{agent?}` -> 202 `{}`: every open page goes to that agent's chat (none: main's)."""
    agent = (await read_json_object(request)).get("agent")
    shown = None if agent is None else checked_agent_id(agent)
    services = request.app[SERVICES_KEY]
    services.events.publish(SHOW_EVENT, {"id": new_event_id(), "agent": shown})
    return web.json_response({}, status=202)


ROUTES = (RouteSpec("POST", "/api/desktop/show", show, LOCAL),)

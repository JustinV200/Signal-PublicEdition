"""GET and POST /api/throttled-mode: fewer agents at once while it is on.

Both reply 200 `{on, agents, working, waiting}`: the switch, how many agents may work at once
while it is on, how many work and how many wait for a place. POST takes `{on?, agents?}` and
changes what it is given; a running turn is never stopped (the sessions daemon's
`throttled_mode` op). A daemon that can't be reached, or is too old to know the op, is a 502
`{error}`. Every page gets the answer as a `throttled_mode` event (agents/bridge).

The phone door has it too: it only limits how many agents work. The desktop door serves the
same handlers under its own path (routes/desktop/throttled_mode.py).
"""

from typing import Any

from aiohttp import web

from signal_console.agents import DaemonError
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import REMOTE, RouteSpec
from signal_console.server.services import SERVICES_KEY

# The sessions daemon refuses more, too; web/src/throttled/words.ts has the same number.
MAX_AGENTS = 100


async def get_throttled_mode(request: web.Request) -> web.Response:
    """The switch, its setting and the counts now."""
    return await _throttled_mode(request, {})


async def post_throttled_mode(request: web.Request) -> web.Response:
    """Change it; 400 for neither key, an `on` that isn't a boolean or `agents` out of range."""
    body = await read_json_object(request)
    changes = {key: body[key] for key in ("on", "agents") if key in body}
    if not changes:
        raise bad_request("give on, agents or both")
    if not isinstance(changes.get("on", False), bool):
        raise bad_request("on must be true or false")
    agents = changes.get("agents", 1)
    if type(agents) is not int or not 1 <= agents <= MAX_AGENTS:
        raise bad_request(f"agents must be 1 to {MAX_AGENTS}")
    return await _throttled_mode(request, changes)


async def _throttled_mode(request: web.Request, changes: dict[str, Any]) -> web.Response:
    """Run the daemon's op, tell the pages and pass its answer on."""
    try:
        return web.json_response(await request.app[SERVICES_KEY].bridge.throttled_mode(changes))
    except DaemonError as error:
        raise bad_gateway(error) from error


ROUTES = (
    RouteSpec("GET", "/api/throttled-mode", get_throttled_mode, REMOTE),
    RouteSpec("POST", "/api/throttled-mode", post_throttled_mode, REMOTE),
)

"""Marks on Home's tree: POST /api/agent/pin (local), /opened and /read (remote).

pin sets or clears an agent's pin (Home's Pin button is desktop-only); opened tells the daemon
the owner opened an agent's view (it only reorders rows); read marks one agent's (or, with no
agent, every agent's) new messages as seen. The phone's chat opens and reads too, so those two
are on both doors. Each one asks the tree to be read again afterwards. A daemon that can't be
reached is a 502 `{error}`.
"""

from typing import Any

from aiohttp import web

from signal_console.agents import DaemonError
from signal_console.server.routes.agents.ids import checked_agent_id
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, REMOTE, RouteSpec
from signal_console.server.services import SERVICES_KEY


async def _call_and_refresh(request: web.Request, op: str, args: dict[str, Any]) -> Any:
    """Run one daemon op, then ask the bridge for a fresh tree; 502 when the daemon fails."""
    services = request.app[SERVICES_KEY]
    try:
        result = await services.daemon.call(op, args)
    except DaemonError as error:
        raise bad_gateway(error) from error
    services.bridge.refresh_tree()
    return result


async def pin(request: web.Request) -> web.Response:
    """`{agent, pinned}` -> `{pinned}`: pin an agent to Home's top group, or unpin it."""
    body = await read_json_object(request)
    agent = checked_agent_id(body.get("agent"))
    is_pinned = body.get("pinned")
    if not isinstance(is_pinned, bool):
        raise bad_request("pinned must be true or false")
    result = await _call_and_refresh(request, "pin_agent", {"id": agent, "pinned": is_pinned})
    # Reply with what the daemon says it is now (the request, if it sent nothing usable).
    now_pinned = result.get("pinned") if isinstance(result, dict) else None
    return web.json_response({"pinned": now_pinned if isinstance(now_pinned, bool) else is_pinned})


async def opened(request: web.Request) -> web.Response:
    """`{agent}` -> `{ok}`: the owner opened this agent's view (it sorts up the tree)."""
    agent = checked_agent_id((await read_json_object(request)).get("agent"))
    await _call_and_refresh(request, "note_interaction", {"id": agent})
    return web.json_response({"ok": True})


async def read(request: web.Request) -> web.Response:
    """`{agent?}` -> `{ok}`: mark that agent's new messages seen (every agent's when absent)."""
    agent = (await read_json_object(request)).get("agent")
    args = {} if agent is None else {"id": checked_agent_id(agent)}
    await _call_and_refresh(request, "mark_read", args)
    return web.json_response({"ok": True})


ROUTES = (
    RouteSpec("POST", "/api/agent/pin", pin, LOCAL),
    RouteSpec("POST", "/api/agent/opened", opened, REMOTE),
    RouteSpec("POST", "/api/agent/read", read, REMOTE),
)

"""The agent routes: chat to any agent, Clear, Restart, Start main, Allow/Deny, full auto (7.1-7.4).

Each calls the sessions daemon through the console's own client. A daemon
that can't be reached or refuses is a 502 `{error}` (internal errors without
their details, `DaemonError.public_text`). Replies carry no local paths: the
page sees what changed through the agent events (agents/bridge).

Every route here is on the phone door too (full auto included: both pages
warn before turning it on); the phone has its own send handler (marked and
rate-limited, server/remote/app.py).
"""

import re
from collections.abc import Awaitable
from dataclasses import replace
from typing import Any

from aiohttp import web

from signal_console.agents import ConsoleRequest, DaemonError, RequestError, chat_request
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import REMOTE, RouteSpec
from signal_console.server.services import SERVICES_KEY

# The daemon's agent id shape (managed ids and Claude session UUIDs); checked here first too.
AGENT_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
# console_approver's ids: "a-" and 8 hex digits.
APPROVAL_ID_PATTERN = re.compile(r"a-[0-9a-f]{8}")
SEND_MODES = {"queue": False, "stop": True}  # mode -> Stop & send?


def agent_send_request(body: dict[str, Any], via: str | None = None) -> ConsoleRequest:
    """The request a `{agent?, text, mode?}` body asks for.

    Args:
        body: The request's JSON object. No `agent` (or null) means main;
            `mode` is "queue" (the default) or "stop" (Stop & send).
        via: PHONE_VIA from the phone door, else None.

    Raises:
        web.HTTPBadRequest: Bad text, agent id or mode.
    """
    mode = body.get("mode", "queue")
    if not isinstance(mode, str) or mode not in SEND_MODES:
        raise bad_request('mode must be "queue" or "stop"')
    agent = body.get("agent")
    if agent is not None:
        agent = _agent_id(agent)
    try:
        request = chat_request(body.get("text"), via)
    except RequestError as error:
        raise bad_request(str(error)) from error
    return replace(request, agent=agent, stop=SEND_MODES[mode])


async def send(request: web.Request) -> web.Response:
    """`{agent?, text, mode?}` -> 202 `{id}`; the text is delivered in the background."""
    console_request = agent_send_request(await read_json_object(request))
    dispatcher = request.app[SERVICES_KEY].dispatcher
    return web.json_response({"id": dispatcher.submit(console_request)}, status=202)


async def clear(request: web.Request) -> web.Response:
    """`{agent}` -> `{ok}`: clear it through a handoff (it keeps its id and place in the tree)."""
    agent = _agent_id((await read_json_object(request)).get("agent"))
    await _call(request, "clear", {"id": agent})
    return web.json_response({"ok": True})


async def restart(request: web.Request) -> web.Response:
    """`{agent}` -> `{ok}`: start a dead agent again under the same id."""
    agent = _agent_id((await read_json_object(request)).get("agent"))
    await _call(request, "restart", {"id": agent})
    return web.json_response({"ok": True})


async def start_main(request: web.Request) -> web.Response:
    """`{}` -> `{ok}`: start main if it isn't running (`ensure_main`)."""
    await _call(request, "ensure_main", {})
    return web.json_response({"ok": True})


async def approve(request: web.Request) -> web.Response:
    """`{id, allow}` -> `{answered}`: false when the call had already ended (a stale card)."""
    body = await read_json_object(request)
    approval_id, is_allowed = body.get("id"), body.get("allow")
    if not isinstance(approval_id, str) or not APPROVAL_ID_PATTERN.fullmatch(approval_id):
        raise bad_request("id must be an approval id")
    if not isinstance(is_allowed, bool):
        raise bad_request("allow must be true or false")
    result = await _call(request, "approve", {"id": approval_id, "allow": is_allowed})
    return web.json_response({"answered": bool(result.get("answered"))})


async def full_auto(request: web.Request) -> web.Response:
    """`{on}` -> `{on}`: full auto for every agent (each page warns before turning it on)."""
    is_on = (await read_json_object(request)).get("on")
    if not isinstance(is_on, bool):
        raise bad_request("on must be true or false")
    services = request.app[SERVICES_KEY]
    is_now_on = await _daemon_answer(services.bridge.set_full_auto(is_on))
    # Says where it came from, so a change nobody at the PC made is seen.
    services.events.note(f"Full auto turned {'on' if is_now_on else 'off'} from {services.page}.")
    return web.json_response({"on": is_now_on})


def _agent_id(value: Any) -> str:
    """A checked agent id; 400 otherwise."""
    if not isinstance(value, str) or not AGENT_ID_PATTERN.fullmatch(value):
        raise bad_request("agent must be an agent id")
    return value


async def _call(request: web.Request, op: str, args: dict[str, Any]) -> dict[str, Any]:
    """One daemon op's result as a dict ({} for anything else); 502 when the daemon fails."""
    result = await _daemon_answer(request.app[SERVICES_KEY].daemon.call(op, args))
    return result if isinstance(result, dict) else {}


async def _daemon_answer(call: Awaitable[Any]) -> Any:
    """Await a daemon call, turning DaemonError into a 502 `{error}`."""
    try:
        return await call
    except DaemonError as error:
        raise bad_gateway(error) from error


ROUTES = (
    # /api/send is the same send with only `{text}`: to main, queued.
    RouteSpec("POST", "/api/send", send, REMOTE),
    RouteSpec("POST", "/api/agent/send", send, REMOTE),
    RouteSpec("POST", "/api/agent/clear", clear, REMOTE),
    RouteSpec("POST", "/api/agent/restart", restart, REMOTE),
    RouteSpec("POST", "/api/agent/start-main", start_main, REMOTE),
    RouteSpec("POST", "/api/approve", approve, REMOTE),  # the Allow/Deny cards (spec 7.4)
    RouteSpec("POST", "/api/full-auto", full_auto, REMOTE),
)

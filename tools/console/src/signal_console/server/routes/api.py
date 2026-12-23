"""The page's JSON routes: /api/login, /api/state, /api/health and /api/action.

/api/action runs a button in the server itself. /api/send (chat to main) is
with the other agent routes, in agents.py.

The guard (server/security) has already checked Host, Origin and, except for
login, the X-Console-Token header.
"""

import asyncio
import json
from typing import Any

from aiohttp import web

from signal_console.actions import SAVE_ACTIONS, ActionError, plan_action
from signal_console.health import health_rows
from signal_console.server.action_runner import ActionBusy
from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, REMOTE, RouteSpec
from signal_console.server.security import HTTP_UNAUTHORIZED, LOGIN_PATH, signed_out_body
from signal_console.server.services import SERVICES_KEY, Services

BAD_LOGIN_KEY = "that login key is wrong, used or expired"


async def login(request: web.Request) -> web.Response:
    """`{key}` (a one-time key from `console open`) -> 200 `{token}`, else 401 (signed_out_body).

    The page sends the token as X-Console-Token on every other /api call.
    """
    auth = request.app[SERVICES_KEY].auth
    key = (await read_json_object(request)).get("key")
    token = auth.log_in(key) if isinstance(key, str) else None
    if token is None:
        # Its own reason, so an expired key doesn't read as the generic "not signed in".
        return web.json_response(signed_out_body(BAD_LOGIN_KEY), status=HTTP_UNAUTHORIZED)
    return web.json_response({"token": token})


async def state(request: web.Request) -> web.Response:
    """The voice, board, models and away status."""
    return web.json_response(await request.app[SERVICES_KEY].status.snapshot())


async def health(request: web.Request) -> web.Response:
    """`{rows: [{id, name, level, state, words, fix, command}]}`: what `console doctor` prints.

    Local reads only, in a thread (the process table scan takes tens of ms). No
    row carries a socket name, key or token.
    """
    paths = request.app[SERVICES_KEY].health
    rows = await asyncio.to_thread(health_rows, paths)
    return web.json_response({"rows": [row.as_json() for row in rows]})


async def action(request: web.Request) -> web.Response:
    """`{action, args?}` -> 202 `{id}`; the server runs the button itself, in the background.

    400 for an unknown action or a bad argument, 409 while an action sharing
    its lock (voice, or board) still runs. The result comes as `delivery` events.
    """
    return await run_action(request.app[SERVICES_KEY], await read_json_object(request))


async def run_action(services: Services, body: dict[str, Any]) -> web.Response:
    """Plan and start the action a request body names (the local and phone action routes).

    Args:
        services: The app's services.
        body: The request's JSON object, `{action, args?}`.

    Returns:
        202 `{id}`.

    Raises:
        web.HTTPBadRequest: An unknown action or a bad argument.
        web.HTTPConflict: An action sharing its lock still runs.
    """
    args = body.get("args") or {}
    if not isinstance(args, dict):
        raise bad_request("args must be a JSON object")
    # Only actions that name a save need the saves, and reading them costs a whiteboard request.
    # (A non-string action, e.g. a list, isn't hashable, so it's checked as a string first.)
    action_name = body.get("action")
    names_save = isinstance(action_name, str) and action_name in SAVE_ACTIONS
    saves = await services.status.saves() if names_save else {}
    try:
        plan = plan_action(action_name, args, saves)
    except ActionError as error:
        raise bad_request(str(error)) from error
    try:
        message_id = services.actions.submit(plan)
    except ActionBusy as error:
        raise web.HTTPConflict(
            text=json.dumps({"error": str(error)}), content_type="application/json"
        ) from error
    return web.json_response({"id": message_id}, status=202)


# The phone door has its own login, state and action handlers (server/remote/app.py).
ROUTES = (
    RouteSpec("POST", LOGIN_PATH, login, REMOTE),
    RouteSpec("GET", "/api/state", state, REMOTE),
    RouteSpec("GET", "/api/health", health, LOCAL),  # local paths in the rows
    RouteSpec("POST", "/api/action", action, REMOTE),  # the phone: voice start and stop only
)

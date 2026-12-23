"""The model menu: GET /api/agent/models, POST /api/agent/model and /api/agent/subagent-model.

All door: local, since switching is the PC's only. The rules are the sessions daemon's; its
refusal is passed on in a 502 `{error}`. Both POSTs ask for a fresh tree. A model named by
its file shows only the file's name; its `ref` stays whole, for the daemon to read back.
"""

from typing import Any

from aiohttp import web

from signal_console.agents import DaemonError
from signal_console.agents.bridge import without_model_path
from signal_console.server.routes.agents.ids import checked_agent_id
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY

# The daemon's cap on a model string: "local/" and a 512-character file path.
MAX_MODEL_CHARS = 518
WHEN = ("now", "next")
# How a daemon from before these ops answers them.
UNKNOWN_OP = "unknown op"
NEWER_DAEMON = "This needs a newer sessions daemon. Restart it, then try again."


async def _call(request: web.Request, op: str, args: dict[str, Any]) -> Any:
    """One daemon op; 502 `{error}` when it fails, is refused or is too old to know it."""
    try:
        return await request.app[SERVICES_KEY].daemon.call(op, args)
    except DaemonError as error:
        if str(error).startswith(UNKNOWN_OP):
            raise bad_gateway(DaemonError(NEWER_DAEMON)) from error
        raise bad_gateway(error) from error


def _checked_model(value: Any) -> str:
    """The value when it can be a model string.

    Raises:
        web.HTTPBadRequest: It is missing, blank or too long.
    """
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_MODEL_CHARS:
        raise bad_request("model must be a model name")
    return value


async def options(request: web.Request) -> web.Response:
    """`?agent=` -> the daemon's `{usage, refused, groups}`."""
    agent = checked_agent_id(request.query.get("agent"))
    menu = await _call(request, "switch_options", {"agent": agent})
    for group in menu["groups"]:
        for option in group["options"]:
            option["label"] = without_model_path(option["label"])
    return web.json_response(menu)


async def switch(request: web.Request) -> web.Response:
    """`{agent, model}` -> `{state: "switched", label}`."""
    body = await read_json_object(request)
    args = {
        "agent": checked_agent_id(body.get("agent")),
        "model": _checked_model(body.get("model")),
    }
    result = await _call(request, "switch_model", args)
    request.app[SERVICES_KEY].bridge.refresh_tree()
    return web.json_response(result | {"label": without_model_path(result.get("label"))})


async def subagent(request: web.Request) -> web.Response:
    """`{agent, subagent, model, when: "now"|"next"}` -> `{asked: true}`."""
    body = await read_json_object(request)
    args = {
        "agent": checked_agent_id(body.get("agent")),
        "subagent": checked_agent_id(body.get("subagent"), "subagent"),
        "model": _checked_model(body.get("model")),
        "when": body.get("when"),
    }
    if args["when"] not in WHEN:
        raise bad_request('when must be "now" or "next"')
    result = await _call(request, "subagent_model", args)
    request.app[SERVICES_KEY].bridge.refresh_tree()
    return web.json_response(result)


ROUTES = (
    RouteSpec("GET", "/api/agent/models", options, LOCAL),
    RouteSpec("POST", "/api/agent/model", switch, LOCAL),
    RouteSpec("POST", "/api/agent/subagent-model", subagent, LOCAL),
)

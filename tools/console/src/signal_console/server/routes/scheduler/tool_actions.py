"""POST /api/scheduler/tool-action {tool, id, action} (door: local): pause, resume, run or
remove one of a tool's own schedules, and POST /tool-set {tool, id, when?, options?}: change its
time or its action's options (the schedules contract).

Only a tool that offers the contract is allowed, with a checked id, action, time and options,
before any command line is built. Answers `{ok: true}`, or a 502 with the tool's last line.
"""

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.scheduler.common import (
    PATH,
    cli_json,
    field,
    scheduler_context,
)
from signal_console.server.schedule_events import schedules_changed
from signal_console.server.services import SERVICES_KEY
from signal_console.server.tool_pages.schedule import (
    TOOL_ACTIONS,
    check_contract_id,
    check_options,
    check_when_text,
    contract_tools,
    tool_action,
    tool_set,
)

ACTIVITY_WORDS = {"run": "run now", "remove": "removed"}


async def _done(tool: str, schedule_id: str, action: str) -> dict:
    await tool_action(tool, schedule_id, action)
    return {"ok": True}


async def _set_done(tool: str, schedule_id: str, when: str | None, options: dict) -> dict:
    await tool_set(tool, schedule_id, when, options)
    return {"ok": True}


def _contract_tool(body: dict, tools: dict[str, str]) -> str:
    """The body's tool when it offers the schedules contract, else a 400."""
    tool = body.get("tool")
    if not isinstance(tool, str) or tool not in tools:
        raise bad_request("tool must be a tool that lists its own schedules")
    return tool


async def post_tool_action(request: web.Request) -> web.Response:
    """`{tool, id, action}` -> `{ok: true}`; the contract cache is dropped."""
    body = await read_json_object(request)
    tools = contract_tools()
    tool, action = _contract_tool(body, tools), body.get("action")
    if action not in TOOL_ACTIONS:
        raise bad_request(f"action must be one of {', '.join(TOOL_ACTIONS)}")
    schedule_id = field(check_contract_id, body.get("id"))
    reply = await cli_json(_done(tool, schedule_id, action))
    # Run changes no schedule, but it does change the row's last run, so it re-reads too.
    schedules_changed(request.app[SERVICES_KEY], tool)
    words = ACTIVITY_WORDS.get(action, action)
    scheduler_context(request).activity.record(words, f"{tools[tool]}: {schedule_id}")
    return web.json_response(reply)


async def post_tool_set(request: web.Request) -> web.Response:
    """`{tool, id, when?, options?}` -> `{ok: true}`; at least one of `when` and `options`."""
    body = await read_json_object(request)
    tools = contract_tools()
    tool = _contract_tool(body, tools)
    schedule_id = field(check_contract_id, body.get("id"))
    if body.get("when") is None and body.get("options") is None:
        raise bad_request("send a new time (when) or options to change")
    when = None if body.get("when") is None else field(check_when_text, body["when"])
    options = {} if body.get("options") is None else field(check_options, body["options"])
    reply = await cli_json(_set_done(tool, schedule_id, when, options))
    schedules_changed(request.app[SERVICES_KEY], tool)
    scheduler_context(request).activity.record("changed", f"{tools[tool]}: {schedule_id}")
    return web.json_response(reply)


ROUTES = (
    RouteSpec("POST", f"{PATH}/tool-action", post_tool_action, LOCAL),
    RouteSpec("POST", f"{PATH}/tool-set", post_tool_set, LOCAL),
)

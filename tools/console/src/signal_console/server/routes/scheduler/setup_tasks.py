"""POST /api/scheduler/setup-task {tool, action} and /setup-task/set {tool, when} (door: local):
pause, resume, remove or retime one of Signal's own scheduled tasks, through setup.

The row is read from setup's cached status so a refusal has the page's words (no task, a
protected task, a task already missing). setup checks again. Resume on a missing task is
"Set up again". Writes are exclusive; the status cache is dropped after one. Answers
`{ok: true, row, messages}` (setup's JSON), a 409 when setup is busy, a 502 when it fails.
"""

from typing import Any

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.scheduler.common import PATH, field, scheduler_context
from signal_console.server.routes.tool_pages.common import json_error
from signal_console.server.schedule_events import schedules_changed
from signal_console.server.services import SERVICES_KEY
from signal_console.server.tool_pages import ProviderContext
from signal_console.server.tool_pages.frame import status_cache_for
from signal_console.server.tool_pages.schedule import (
    SETUP_ACTIONS,
    check_when_text,
    setup_autostart,
)
from signal_console.setup_cli import SetupBusy, check_registry_id
from signal_console.tool_switches import SetupFailed

BUSY_WORDS = "setup is busy with another change; try again in a moment"
PROTECTED_ACTIONS = ("pause", "remove", "set")
ACTIVITY_WORDS = {"pause": "paused", "resume": "resumed", "remove": "removed", "set": "changed"}


async def _task_row(ctx: ProviderContext, tool: str, action: str) -> dict[str, Any]:
    """The tool's setup row, or a 400 with the words of why `action` can't be done to it."""
    try:
        snapshot = await status_cache_for(ctx.setup).snapshot()
    except SetupFailed as error:
        raise json_error(web.HTTPBadGateway, str(error)) from error
    row = next((task for task in snapshot.autostart if task.get("tool") == tool), None)
    if row is None and snapshot.autostart_error:
        raise json_error(web.HTTPBadGateway, snapshot.autostart_error)
    if row is None:
        raise bad_request(f"{tool} has no scheduled task")
    protected = row.get("protected")
    if isinstance(protected, str) and protected and action in PROTECTED_ACTIONS:
        raise bad_request(protected)
    if row.get("state") == "missing" and action in ("remove", "set"):
        raise bad_request("it isn't set up")
    return row


async def _write(request: web.Request, tool: str, action: str, args: list[str]) -> web.Response:
    """Check the row, run `setup autostart <tool> <args>`, drop the cache, log the activity."""
    ctx = scheduler_context(request)
    row = await _task_row(ctx, tool, action)
    try:
        reply = await setup_autostart(ctx.setup, [tool, *args])
    except SetupBusy as error:
        raise json_error(web.HTTPConflict, BUSY_WORDS) from error
    except SetupFailed as error:
        raise json_error(web.HTTPBadGateway, str(error)) from error
    status_cache_for(ctx.setup).invalidate([tool])
    schedules_changed(request.app[SERVICES_KEY], tool)
    messages = [m for m in reply.get("messages") or [] if isinstance(m, str)]
    name = str(reply.get("task") or row.get("task") or tool)
    text = f"Setup: {name}" + (f": {messages[0]}" if messages else "")
    ctx.activity.record(ACTIVITY_WORDS[action], text)
    shown = {key: value for key, value in reply.items() if key != "messages"}
    return web.json_response({"ok": True, "row": shown, "messages": messages})


def _tool(body: dict[str, Any]) -> str:
    return field(lambda v: check_registry_id({"tool": v}, "tool"), body.get("tool"))


async def post_setup_task(request: web.Request) -> web.Response:
    """`{tool, action}` -> `{ok, row, messages}`; action is pause, resume or remove."""
    body = await read_json_object(request)
    action = body.get("action")
    if action not in SETUP_ACTIONS:
        raise bad_request(f"action must be one of {', '.join(SETUP_ACTIONS)}")
    return await _write(request, _tool(body), action, [SETUP_ACTIONS[action]])


async def post_setup_task_set(request: web.Request) -> web.Response:
    """`{tool, when}` -> `{ok, row, messages}`; `setup autostart <tool> set --when=<when>`."""
    body = await read_json_object(request)
    when = field(check_when_text, body.get("when"))
    return await _write(request, _tool(body), "set", ["set", f"--when={when}"])


ROUTES = (
    RouteSpec("POST", f"{PATH}/setup-task", post_setup_task, LOCAL),
    RouteSpec("POST", f"{PATH}/setup-task/set", post_setup_task_set, LOCAL),
)

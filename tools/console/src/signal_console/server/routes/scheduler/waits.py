"""POST /api/scheduler/wait/cancel {id} and /wait/edit {id, what?, trigger?} (door: local):
end or change an agent's wait through the daemon.

Cancel: the daemon ends the wait and deletes its scheduler item. Edit: the daemon rewrites the
item as that agent (`edit_wait`). Both answer `{ok: true, wait: <view>}` and write an activity
row (`cancelled`, `changed`); a refusal is a 502 with the daemon's words (an older daemon
without `edit_wait` gets words saying to restart it).
"""

from aiohttp import web

from signal_console.agents import DaemonError
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.scheduler.common import PATH, TOOL, field, scheduler_context
from signal_console.server.routes.tool_pages.common import json_error
from signal_console.server.schedule_events import schedules_changed
from signal_console.server.services import SERVICES_KEY
from signal_console.server.tool_pages.schedule import (
    MAX_TRIGGER_JSON_CHARS,
    check_json_size,
    check_wait_id,
    local_wait,
)

MAX_WHAT_CHARS = 300
UNKNOWN_OP = "unknown op"  # the daemon's words for an op it doesn't have (ipc/protocol.py)
OLD_DAEMON_WORDS = "the sessions daemon is older than this page; restart it to edit waits"


async def post_cancel(request: web.Request) -> web.Response:
    """`{id}` -> `{ok: true, wait}`."""
    wait_id = field(check_wait_id, (await read_json_object(request)).get("id"))
    ctx = scheduler_context(request)
    try:
        view = await ctx.daemon.call("cancel_wait", {"id": wait_id})
    except DaemonError as error:
        raise bad_gateway(error) from error
    wait = local_wait(view) if isinstance(view, dict) else {}
    ctx.activity.record("cancelled", f"wait: {wait.get('what')} ({wait.get('agent')})")
    schedules_changed(request.app[SERVICES_KEY], TOOL)
    return web.json_response({"ok": True, "wait": wait})


def _edit_args(body: dict) -> dict:
    """The `edit_wait` arguments from the body: the id, and `what` and/or `trigger`."""
    args: dict = {"id": field(check_wait_id, body.get("id"))}
    what = body.get("what")
    if what is not None:
        if not isinstance(what, str) or not 1 <= len(what) <= MAX_WHAT_CHARS:
            raise bad_request(f"what must be text of 1 to {MAX_WHAT_CHARS} characters")
        args["what"] = what
    if body.get("trigger") is not None:
        args["trigger"] = field(
            lambda v: check_json_size(v, MAX_TRIGGER_JSON_CHARS, "trigger"), body["trigger"]
        )
    if len(args) == 1:
        raise bad_request("send what or trigger to change")
    return args


async def post_edit(request: web.Request) -> web.Response:
    """`{id, what?, trigger?}` -> `{ok, wait}`."""
    args = _edit_args(await read_json_object(request))
    ctx = scheduler_context(request)
    try:
        view = await ctx.daemon.call("edit_wait", args)
    except DaemonError as error:
        if UNKNOWN_OP in error.public_text():
            raise json_error(web.HTTPBadGateway, OLD_DAEMON_WORDS) from error
        raise bad_gateway(error) from error
    wait = local_wait(view) if isinstance(view, dict) else {}
    ctx.activity.record("changed", f"wait: {wait.get('what')} ({wait.get('agent')})")
    schedules_changed(request.app[SERVICES_KEY], TOOL)
    return web.json_response({"ok": True, "wait": wait})


ROUTES = (
    RouteSpec("POST", f"{PATH}/wait/cancel", post_cancel, LOCAL),
    RouteSpec("POST", f"{PATH}/wait/edit", post_edit, LOCAL),
)

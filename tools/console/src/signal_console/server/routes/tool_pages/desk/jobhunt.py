"""The job hunt page's run and stop routes (door: local).

`POST /api/tools/jobhunt/run {}` starts the scheduled task and answers `{ok, log}` once the
run's log appears (409 when it can't start now, 504 when no log appears in 30 s, 502 when the
command fails). `POST /api/tools/jobhunt/stop {}` stops the current run (409 when none goes).
Each writes an activity row.
"""

from aiohttp import web

from signal_console.server.routes.json_body import read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import context_for, json_error
from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.desk import RunNotStarted, RunRefused, start_run, stop_run

TOOL = "jobhunt"


def _failure(error: ToolReadError) -> web.HTTPException:
    """The response for a failed action: 409 refused, 504 no run log, else 502."""
    if isinstance(error, RunRefused):
        return json_error(web.HTTPConflict, error.words)
    if isinstance(error, RunNotStarted):
        return json_error(web.HTTPGatewayTimeout, error.words)
    return json_error(web.HTTPBadGateway, error.words)


async def post_run(request: web.Request) -> web.Response:
    """`{}` -> `{ok: true, log}`; a run has started."""
    await read_json_object(request)
    ctx = context_for(request, TOOL)
    try:
        log = await start_run(ctx)
    except ToolReadError as error:
        raise _failure(error) from error
    ctx.activity.record("run", "run started from this page")
    return web.json_response({"ok": True, "log": log})


async def post_stop(request: web.Request) -> web.Response:
    """`{}` -> `{ok: true}`; the run was stopped."""
    await read_json_object(request)
    ctx = context_for(request, TOOL)
    try:
        await stop_run(ctx)
    except ToolReadError as error:
        raise _failure(error) from error
    ctx.activity.record("run", "run stopped from this page")
    return web.json_response({"ok": True})


ROUTES = (
    RouteSpec("POST", f"/api/tools/{TOOL}/run", post_run, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/stop", post_stop, LOCAL),
)

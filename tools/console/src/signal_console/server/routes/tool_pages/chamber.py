"""The analysis chamber page's run routes (door: local).

`POST /api/tools/analysis-chamber/cancel {run}` cancels a run (200 `{ok}`, or 502 `{error}`
with the CLI's last line) and writes a `cancelled` activity row. `GET
/api/tools/analysis-chamber/run?id=` answers `analysis-chamber status <id>` as printed, for
the Details block. Both check the run id before it reaches a command line.
"""

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import context_for, json_error
from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.agents import (
    CHAMBER_PROVIDER,
    cancel,
    check_run_id,
    run_status,
)

PATH = "/api/tools/analysis-chamber"


def _run_id(value: object) -> str:
    """A checked run id (400 otherwise)."""
    try:
        return check_run_id(value)
    except ValueError as error:
        raise bad_request(str(error)) from error


async def post_cancel(request: web.Request) -> web.Response:
    """`{run}` -> `{ok: true}`; the run is cancelled and a row is written."""
    run_id = _run_id((await read_json_object(request)).get("run"))
    ctx = context_for(request, CHAMBER_PROVIDER.tool)
    try:
        await cancel(ctx, run_id)
    except ToolReadError as error:
        raise json_error(web.HTTPBadGateway, error.words) from error
    ctx.activity.record("cancelled", f"run {run_id} cancelled from this page")
    return web.json_response({"ok": True})


async def get_run(request: web.Request) -> web.Response:
    """`?id=` -> the run's status JSON as the chamber prints it."""
    run_id = _run_id(request.query.get("id"))
    try:
        status = await run_status(context_for(request, CHAMBER_PROVIDER.tool), run_id)
    except ToolReadError as error:
        raise json_error(web.HTTPBadGateway, error.words) from error
    return web.json_response(status)


ROUTES = (
    RouteSpec("POST", f"{PATH}/cancel", post_cancel, LOCAL),
    RouteSpec("GET", f"{PATH}/run", get_run, LOCAL),
)

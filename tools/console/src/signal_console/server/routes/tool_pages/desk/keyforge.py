"""The KeyForge page's open-window route (door: local).

`POST /api/tools/keyforge/open {}` starts the KeyForge window detached. 409 `{error}` when
the check refuses (the model files aren't in place), 502 `{error}` when it can't start.
"""

from aiohttp import web

from signal_console.server.routes.json_body import read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import context_for, json_error
from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.desk import NotReady, open_window

TOOL = "keyforge"


async def post_open(request: web.Request) -> web.Response:
    """`{}` -> `{ok: true}`; the window is starting."""
    await read_json_object(request)
    ctx = context_for(request, TOOL)
    try:
        await open_window(ctx)
    except NotReady as error:
        raise json_error(web.HTTPConflict, error.words) from error
    except ToolReadError as error:
        raise json_error(web.HTTPBadGateway, error.words) from error
    ctx.activity.record("opened", "window opened from this page")
    return web.json_response({"ok": True})


ROUTES = (RouteSpec("POST", f"/api/tools/{TOOL}/open", post_open, LOCAL),)

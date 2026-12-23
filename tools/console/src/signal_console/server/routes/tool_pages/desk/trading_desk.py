"""The trading desk page's pause route (door: local).

`POST /api/tools/trading-desk/pause {book: <name> | null, paused: bool}` pauses or resumes
one book (null: every book) through the CLI and writes an activity row. 400 for a body that
isn't that, 502 `{error}` with the CLI's words when it fails (the daemon is down).
"""

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import context_for, json_error
from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.desk import check_book, set_paused

TOOL = "trading-desk"


async def post_pause(request: web.Request) -> web.Response:
    """`{book, paused}` -> `{ok: true}`; the book (or all) is paused or resumed."""
    body = await read_json_object(request)
    paused = body.get("paused")
    if not isinstance(paused, bool):
        raise bad_request("paused must be true or false")
    try:
        book = check_book(body.get("book"))
    except ValueError as error:
        raise bad_request(str(error)) from error
    ctx = context_for(request, TOOL)
    try:
        await set_paused(ctx, book, paused)
    except ToolReadError as error:
        raise json_error(web.HTTPBadGateway, error.words) from error
    word = "paused" if paused else "resumed"
    ctx.activity.record(
        word, f"{book} {word} from this page" if book else f"every book {word} from this page"
    )
    return web.json_response({"ok": True})


ROUTES = (RouteSpec("POST", f"/api/tools/{TOOL}/pause", post_pause, LOCAL),)

"""The comms pages' action routes (door: local): Run now (mail digest) and Got it (brief).

`POST /api/tools/mail-digest/run` starts `mail-digest --now` (no body is read; 200
`{started, words?}`, 502 `{error}` when uv or the command can't be run). `POST
/api/tools/brief/ack {through}` marks the entries up to `through` seen (200 `{through}`, the
bookmark after) and writes a `seen` activity row. The ack uses the services' `brief_paths`
so a test can point it at a temp folder.
"""

import asyncio
from datetime import datetime

from aiohttp import web
from signal_brief import BriefLogError

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import context_for, json_error
from signal_console.server.services import SERVICES_KEY
from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.comms import ack_seen, start_digest_run

# A seq is a counter; anything bigger is a typo or an attack, not a bookmark.
MAX_SEQ = 10**12


async def post_run(request: web.Request) -> web.Response:
    """Start a digest run: `{started: true}`, or `{started: false, words}` when it can't."""
    ctx = context_for(request, "mail-digest")
    try:
        return web.json_response(await start_digest_run(ctx))
    except ToolReadError as error:
        raise json_error(web.HTTPBadGateway, error.words) from error


async def post_ack(request: web.Request) -> web.Response:
    """`{through}` -> `{through}`: the bookmark after marking the entries up to it seen."""
    through = (await read_json_object(request)).get("through")
    if isinstance(through, bool) or not isinstance(through, int) or not 0 <= through <= MAX_SEQ:
        raise bad_request("through must be a whole number of 0 or more")
    ctx = context_for(request, "brief")
    try:
        bookmark = await asyncio.to_thread(
            ack_seen, request.app[SERVICES_KEY].brief_paths, through, datetime.now().astimezone()
        )
    except BriefLogError as error:
        raise json_error(web.HTTPBadGateway, "the brief's state couldn't be written") from error
    ctx.activity.record("seen", f"you marked it seen (through seq {bookmark})")
    return web.json_response({"through": bookmark})


ROUTES = (
    RouteSpec("POST", "/api/tools/mail-digest/run", post_run, LOCAL),
    RouteSpec("POST", "/api/tools/brief/ack", post_ack, LOCAL),
)

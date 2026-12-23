"""The Audio hub page's device list and voice preview (door: local).

`POST /api/tools/audiohub/preview {voice}` asks the running hub to speak its sample line in that
voice and answers `{ok, words}` with status 200 either way (a stopped hub is data for the
button; 400 only for a voice id that isn't one). It touches nothing, so it writes no activity.

`GET /api/tools/audiohub/devices` runs `audiohub devices --json` and answers `{ok, data}` or
`{ok: false, error, fix?}` with status 200 either way (a failed read is data for the block).
The page asks on open and on Refresh devices only, never on a timer.
"""

import asyncio

from aiohttp import web

from signal_console.hub import check_voice_id, request_hub_preview
from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import context_for
from signal_console.server.tool_pages import read_part
from signal_console.server.tool_pages.hardware import AUDIOHUB_PROVIDER


async def get_devices(request: web.Request) -> web.Response:
    """The device list as one page part."""
    ctx = context_for(request, AUDIOHUB_PROVIDER.tool)
    return web.json_response(await read_part(lambda: AUDIOHUB_PROVIDER.devices(ctx)))


async def post_preview(request: web.Request) -> web.Response:
    """`{voice}` -> `{ok, words}` (200 either way: a stopped hub is data for the button)."""
    try:
        voice = check_voice_id((await read_json_object(request)).get("voice"))
    except ValueError as error:
        raise bad_request(str(error)) from error
    # A blocking socket call, at most about 8 s, so it runs off the event loop.
    outcome = await asyncio.to_thread(request_hub_preview, voice)
    return web.json_response({"ok": outcome.ok, "words": outcome.words})


ROUTES = (
    RouteSpec("GET", "/api/tools/audiohub/devices", get_devices, LOCAL),
    RouteSpec("POST", "/api/tools/audiohub/preview", post_preview, LOCAL),
)

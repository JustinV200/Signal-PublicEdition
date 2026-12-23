"""GET and POST /api/settings/appearance: the saved theme and High contrast switch (plan D14).

Both the desktop page and the phone door have them, each with its own saved
look. GET answers it, `{theme, highContrast}` (Quiet Desk and off when nothing is
saved); POST checks and saves it, 400 for an unknown theme or a non-boolean highContrast.
"""

import asyncio
import json

from aiohttp import web

from signal_console.appearance import AppearanceError, load_appearance, save_appearance
from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import REMOTE, RouteSpec
from signal_console.server.services import SERVICES_KEY
from signal_console.state_files import NO_LOCK

APPEARANCE_PATH = "/api/settings/appearance"


async def get_appearance(request: web.Request) -> web.Response:
    """The saved look, or the defaults."""
    return web.json_response(load_appearance(request.app[SERVICES_KEY].appearance_path))


async def post_appearance(request: web.Request) -> web.Response:
    """`{theme?, highContrast?}` -> the saved look; a key left out keeps its value."""
    body = await read_json_object(request)
    path = request.app[SERVICES_KEY].appearance_path
    try:
        # A thread: the first write locks .state down (icacls on Windows).
        saved = await asyncio.to_thread(save_appearance, path, body)
    except AppearanceError as error:
        raise bad_request(str(error)) from error
    except OSError as error:
        raise web.HTTPInternalServerError(
            text=json.dumps({"error": f"couldn't save the look: {error.strerror or NO_LOCK}"}),
            content_type="application/json",
        ) from error
    return web.json_response(saved)


ROUTES = (
    RouteSpec("GET", APPEARANCE_PATH, get_appearance, REMOTE),
    RouteSpec("POST", APPEARANCE_PATH, post_appearance, REMOTE),
)

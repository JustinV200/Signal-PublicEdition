"""GET and POST /api/ui/prefs: the header's usage windows (plan D2, door: local).

GET answers the saved `{usageWindows}` (both windows when nothing is saved); POST checks
and saves it, 400 for an unknown usage window.
"""

import asyncio
import json
from pathlib import Path

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY
from signal_console.state_files import NO_LOCK
from signal_console.ui_prefs import UI_FILE, UiPrefsError, load_ui_prefs, save_ui_prefs

PREFS_PATH = "/api/ui/prefs"


def _prefs_path(request: web.Request) -> Path:
    """.state/ui.json, beside the appearance file."""
    return request.app[SERVICES_KEY].appearance_path.parent / UI_FILE


async def get_prefs(request: web.Request) -> web.Response:
    """The saved choices, or the defaults."""
    return web.json_response(load_ui_prefs(_prefs_path(request)))


async def post_prefs(request: web.Request) -> web.Response:
    """`{usageWindows?}` -> the saved choices; leaving it out keeps the saved windows."""
    body = await read_json_object(request)
    try:
        # A thread: the first write locks .state down (icacls on Windows).
        saved = await asyncio.to_thread(save_ui_prefs, _prefs_path(request), body)
    except UiPrefsError as error:
        raise bad_request(str(error)) from error
    except OSError as error:
        raise web.HTTPInternalServerError(
            text=json.dumps({"error": f"couldn't save the choice: {error.strerror or NO_LOCK}"}),
            content_type="application/json",
        ) from error
    return web.json_response(saved)


ROUTES = (
    RouteSpec("GET", PREFS_PATH, get_prefs, LOCAL),
    RouteSpec("POST", PREFS_PATH, post_prefs, LOCAL),
)

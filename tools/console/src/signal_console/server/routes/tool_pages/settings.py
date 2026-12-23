"""The tool page's settings routes (door: local): save the changed ones, and read a live list.

GET /api/tools/<tool>/choices?source=<source>: the list behind a settings Select, read from the
tool's page provider (`choices`), as one page part `{ok, data: {options, missing, empty}}`
(status 200 either way; 404 for a source the tool doesn't have).

POST /api/tools/<tool>/settings (door: local): save the page's changed settings through setup.

Body `{"values": {"<setting id>": "<text>"}}`, 1 to 50 pairs. It runs `setup config <tool>
--set ...` once with every pair (setup refuses bad ids and values, and says which) and
answers setup's JSON as it printed it. A `saved` activity row is written for each id setup
says it set.
"""

import re
from typing import Any

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import (
    TOOL_PART,
    context_for,
    json_error,
    tool_of,
)
from signal_console.server.schedule_events import schedules_changed
from signal_console.server.services import SERVICES_KEY
from signal_console.server.tool_pages import read_part, save_settings, status_cache_for
from signal_console.setup_cli import SetupBusy, SetupRequestError
from signal_console.tool_switches import SetupFailed

MAX_VALUES = 50
MAX_SHOWN_VALUE_CHARS = 60
CHOICE_SOURCE = re.compile(r"^[a-z0-9-]{1,40}$")


def _values(body: dict[str, Any]) -> dict[str, str]:
    """The checked `values` of the body (setup's own checks of ids and text come later).

    Raises:
        web.HTTPBadRequest: Not 1 to MAX_VALUES pairs of text to text.
    """
    values = body.get("values")
    if not isinstance(values, dict) or not 0 < len(values) <= MAX_VALUES:
        raise bad_request(f"values must be 1 to {MAX_VALUES} settings")
    if not all(isinstance(v, str) for v in values.values()):
        raise bad_request("every value must be text")
    return values


async def get_choices(request: web.Request) -> web.Response:
    """`?source=` -> the provider's list for a settings Select, as one page part (always 200)."""
    tool, provider = tool_of(request)
    source = request.query.get("source", "")
    if not CHOICE_SOURCE.match(source):
        raise bad_request("source must be 1 to 40 lowercase letters, digits or -")
    reader = getattr(provider, "choices", {}).get(source)
    if reader is None:
        raise json_error(web.HTTPNotFound, f"{tool} has no list called {source}")
    return web.json_response(await read_part(lambda: reader(context_for(request, tool))))


async def post_settings(request: web.Request) -> web.Response:
    """`{values}` -> setup's `{set, errors, reruns, placeholders_left, messages}`."""
    tool, _ = tool_of(request)
    values = _values(await read_json_object(request))
    services = request.app[SERVICES_KEY]
    try:
        result = await save_settings(services.setup, tool, values)
    except SetupRequestError as error:
        raise bad_request(str(error)) from error
    except SetupBusy as error:
        raise json_error(web.HTTPConflict, str(error)) from error
    except SetupFailed as error:
        raise json_error(web.HTTPBadGateway, f"setup couldn't save: {error}") from error
    status_cache_for(services.setup).invalidate([tool])  # the saved values may change a check
    schedules_changed(services, tool)  # a saved run time changes the tool's schedule rows
    ctx = context_for(request, tool)
    for setting_id in result.get("set") or []:
        value = str(values.get(setting_id, ""))[:MAX_SHOWN_VALUE_CHARS]
        ctx.activity.record("saved", f"Settings: {setting_id} → {value}")
    return web.json_response(result)


ROUTES = (
    RouteSpec("GET", f"/api/tools/{TOOL_PART}/choices", get_choices, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL_PART}/settings", post_settings, LOCAL),
)

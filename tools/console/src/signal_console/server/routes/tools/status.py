"""GET /api/setup/status and POST /api/setup/status/refresh (door: local).

The Settings > Tools list reads the console's cached setup status here (no process spawns
while a snapshot is held); Check again posts the refresh, which re-reads one tool or all.
Both answer `{rows, checkedAt, refreshing, error}`; a read that fails with nothing held is 502.
"""

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import json_error
from signal_console.server.services import SERVICES_KEY
from signal_console.setup_cli import SetupRequestError, check_registry_id
from signal_console.setup_snapshot import StatusCache, status_cache_for
from signal_console.tool_switches import SetupFailed


async def _answer(cache: StatusCache, *, force: bool, tool: str | None) -> web.Response:
    """The cache's snapshot as the page's JSON (forced and limited to `tool` for a refresh)."""
    try:
        snapshot = await cache.snapshot(force=force, tools=[tool] if tool else None)
    except SetupFailed as error:
        raise json_error(web.HTTPBadGateway, f"can't read setup status: {error}") from error
    return web.json_response(
        {
            "rows": snapshot.rows,
            "checkedAt": snapshot.checked_at,
            "refreshing": cache.is_refreshing,
            "error": cache.last_error,
        }
    )


async def get_status(request: web.Request) -> web.Response:
    """`{rows, checkedAt, refreshing, error}` from the held snapshot."""
    return await _answer(status_cache_for(request.app[SERVICES_KEY].setup), force=False, tool=None)


async def post_refresh(request: web.Request) -> web.Response:
    """`{tool?}` -> re-read that tool (or all) now, then the same answer as GET."""
    body = await read_json_object(request)
    try:
        tool = check_registry_id(body, "tool") if body.get("tool") is not None else None
    except SetupRequestError as error:
        raise bad_request(str(error)) from error
    cache = status_cache_for(request.app[SERVICES_KEY].setup)
    return await _answer(cache, force=True, tool=tool)


ROUTES = (
    RouteSpec("GET", "/api/setup/status", get_status, LOCAL),
    RouteSpec("POST", "/api/setup/status/refresh", post_refresh, LOCAL),
)

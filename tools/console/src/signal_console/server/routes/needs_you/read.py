"""GET /api/needs-you (door: local): the open waits Home lists.

Replies 200 `{items, count, more, snoozed: {count, next_until}}` (see
`signal_console.needs_you.needs_you_view`), or 502 `{error}` when the brief's log can't be read.
"""

import asyncio

from aiohttp import web

from signal_console.needs_you import needs_you_view
from signal_console.server.routes.needs_you.checks import PATH, guarded, now_local
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY


async def get_needs_you(request: web.Request) -> web.Response:
    """The list, composed from the brief on every poll (local files)."""
    paths = request.app[SERVICES_KEY].brief_paths
    view = await guarded(lambda: asyncio.to_thread(needs_you_view, paths, now_local()))
    return web.json_response(view)


ROUTES = (RouteSpec("GET", PATH, get_needs_you, LOCAL),)

"""The phone door's files: mobile.html at `/` and the built files it loads, nothing else.

The desktop page (index.html) is never served here; mobile.html carries the
saved look (routes.page_with_look). Paths go through the same
text-then-containment check as the local server's static route
(routes.file_in_dist). Any /api path that isn't one of the door's routes
answers 404 for every method, so a route the door doesn't list doesn't exist there.
"""

from pathlib import Path

from aiohttp import web

from signal_console.server.remote.guard import HTTP_UNAVAILABLE, PAGE_NOT_BUILT, PROBLEM_HEADER
from signal_console.server.routes import file_in_dist, page_with_look
from signal_console.server.services import SERVICES_KEY

MOBILE_PAGE = "mobile.html"
PAGE_PATHS = frozenset({"", MOBILE_PAGE})
# What mobile.html loads: Vite's hashed files, the icon and the themes' fonts.
ASSET_PREFIX = "assets/"
FONT_PREFIX = "fonts/"
FONT_SUFFIX = ".woff2"
ICON = "favicon.svg"
NOT_BUILT = "The phone page isn't built yet. On the PC, run .\\setup.cmd console."


def add_mobile_static_routes(app: web.Application, web_dir: Path) -> None:
    """Register the /api 404 catch-all and the page route (add both after the API routes)."""
    root = web_dir.resolve()

    async def unknown_api(request: web.Request) -> web.StreamResponse:
        raise web.HTTPNotFound()

    async def page(request: web.Request) -> web.StreamResponse:
        tail = request.match_info["tail"]
        if tail in PAGE_PATHS:
            mobile = root / MOBILE_PAGE
            if not mobile.is_file():
                # Also for the moment a rebuild has emptied dist/; the app says so and retries.
                headers = {PROBLEM_HEADER: PAGE_NOT_BUILT}
                return web.Response(status=HTTP_UNAVAILABLE, text=NOT_BUILT, headers=headers)
            return page_with_look(mobile, request.app[SERVICES_KEY].appearance_path)
        is_font = tail.startswith(FONT_PREFIX) and tail.endswith(FONT_SUFFIX)
        if not (tail.startswith(ASSET_PREFIX) or tail == ICON or is_font):
            raise web.HTTPNotFound()
        found = file_in_dist(root, tail)
        if found is None:
            raise web.HTTPNotFound()
        return web.FileResponse(found)

    app.router.add_route("*", "/api/{tail:.*}", unknown_api)
    app.router.add_get("/{tail:.*}", page)

"""GET /api/desktop/mail (door: local): new personal email, for a shell's notifications.

Replies 200 `{messages: [{id, account, address, from, subject, at, isChosen}], errors: [text]}`:
`tool_pages.comms.new_mail` reads the mail tool at most once a minute however often it's
asked. 502 `{error}` when the mail tool can't list its accounts.
"""

import json

from aiohttp import web

from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.comms import new_mail


async def get_mail(request: web.Request) -> web.Response:
    """The unread personal mail of the last day, in every account that is signed in."""
    try:
        return web.json_response(await new_mail())
    except ToolReadError as error:
        raise web.HTTPBadGateway(
            text=json.dumps({"error": error.words}), content_type="application/json"
        ) from error


ROUTES = (RouteSpec("GET", "/api/desktop/mail", get_mail, LOCAL),)

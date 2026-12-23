"""Routes for local processes, guarded by the local key instead of a session token.

POST /api/local/login-key: `console open` gets a one-time page login key.
"""

from aiohttp import web

from signal_console.local_api import LOGIN_KEY_PATH
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY


async def login_key(request: web.Request) -> web.Response:
    """A fresh one-time login key for the page."""
    return web.json_response({"key": request.app[SERVICES_KEY].auth.issue_login_key()})


ROUTES = (RouteSpec("POST", LOGIN_KEY_PATH, login_key, LOCAL),)

"""Build the phone door's aiohttp app: its guard and a short route list from the registry.

Every route module declares each route's door (routes/registry.py), and the
door registers only the `remote` ones. REMOTE_ALLOWED (the phone door has it
too) and LOCAL_ONLY (it never does) are views of that registry; a test pins
both sets, so a change to either shows up in review. A route the door doesn't
register doesn't exist there (404), so no bug in a check can expose setup,
models or the local routes. The phone app's rooms service is cut down too
(`for_phone`), so no route there can sign, approve or raise a dialog. Every reply of
status 400 or above closes its connection (`_close_after_error`).
"""

from dataclasses import replace
from pathlib import Path

from aiohttp import web

from signal_console.appearance import PHONE_APPEARANCE_FILE
from signal_console.local_api import MAX_BODY_BYTES, PHONE_LOCAL_PATH
from signal_console.phone import RemoteConfig
from signal_console.server.remote.access import PHONE_KEY, PhoneAccess
from signal_console.server.remote.guard import (
    LOGIN_PATH,
    PAIR_PATH,
    REMOTE_LOGIN_KEY_PATH,
    build_phone_guard,
)
from signal_console.server.remote.handlers import (
    phone_action,
    phone_events,
    phone_login,
    phone_login_key,
    phone_pair,
    phone_send,
    phone_state,
)
from signal_console.server.remote.mobile_static import add_mobile_static_routes
from signal_console.server.remote.rooms import ROOM_HANDLERS
from signal_console.server.routes import (
    Handler,
    Route,
    RouteRegistryError,
    local_only_routes,
    remote_routes,
    route_specs,
)
from signal_console.server.security import add_security_headers
from signal_console.server.services import PHONE_PAGE, SERVICES_KEY, Services

# The static catch-all, as aiohttp names it; both apps add their own, last.
PAGE_ROUTE: Route = ("GET", "/{tail}")

# Remote routes the door serves with its own handler instead of the local one.
PHONE_HANDLERS: dict[Route, Handler] = {
    ("POST", LOGIN_PATH): phone_login,  # bad keys count toward the lockout
    ("GET", "/api/state"): phone_state,  # without HIDDEN_STATE_KEYS
    ("GET", "/api/events"): phone_events,  # the same trim; at most 3 open
    ("POST", "/api/send"): phone_send,  # marked [Signal console, phone]; 20 a minute
    ("POST", "/api/agent/send"): phone_send,  # marked and capped like /api/send
    ("POST", "/api/action"): phone_action,  # voice.start and voice.stop only
    **ROOM_HANDLERS,  # trimmed replies, and the chat cap
}
# Under it, a remote route must have a phone handler: the local ones trim nothing.
ROOMS_PREFIX = "/api/rooms"

# Views of the route registry (each route module's door), plus the routes it doesn't hold.
# Local routes the phone door also has: mobile.html and its files only, for the page.
REMOTE_ALLOWED: frozenset[Route] = remote_routes() | {PAGE_ROUTE}
# Local routes the phone door never has (`/api/local/phone` needs the door, so app.py adds it).
LOCAL_ONLY: frozenset[Route] = local_only_routes() | {("POST", PHONE_LOCAL_PATH)}
# Routes only the phone door has.
PHONE_ONLY: frozenset[Route] = frozenset(
    {
        ("POST", PAIR_PATH),
        ("POST", REMOTE_LOGIN_KEY_PATH),
        ("*", "/api/{tail}"),  # every other /api path is a 404
    }
)


def build_phone_app(
    services: Services, phone: PhoneAccess, config: RemoteConfig, web_dir: Path
) -> web.Application:
    """Wire the phone door.

    Args:
        services: The running server's services (shared with the local app).
        phone: The door's sessions, paired phones and limits.
        config: The host, origin and login the guard accepts.
        web_dir: The built frontend (web/dist); only mobile.html and its files are served.

    Returns:
        The app, ready for an AppRunner (or aiohttp's test client).
    """
    app = web.Application(
        middlewares=[build_phone_guard(config, phone.sessions, phone.lock)],
        client_max_size=MAX_BODY_BYTES,
    )
    # The phone's page sessions, never the desktop's: a desktop token is refused here.
    # Its own saved look too, so a theme change on the PC never reaches the phone, or back.
    app[SERVICES_KEY] = replace(
        services,
        auth=phone.sessions,
        page=PHONE_PAGE,
        rooms=services.rooms.for_phone(),
        appearance_path=services.appearance_path.with_name(PHONE_APPEARANCE_FILE),
    )
    app[PHONE_KEY] = phone
    app.on_response_prepare.append(add_security_headers)
    # A signal, not the guard: aiohttp answers a bad Expect header before middleware runs.
    app.on_response_prepare.append(_close_after_error)
    app.router.add_post(PAIR_PATH, phone_pair)
    app.router.add_post(REMOTE_LOGIN_KEY_PATH, phone_login_key)
    for spec in route_specs():
        if spec.route in REMOTE_ALLOWED:
            handler = PHONE_HANDLERS.get(spec.route, spec.handler)
            app.router.add_route(spec.method, spec.path, handler)
    add_mobile_static_routes(app, web_dir)  # last: its catch-alls would shadow the rest
    return app


async def _close_after_error(_: web.Request, response: web.StreamResponse) -> None:
    # aiohttp's parser adds a chunked request's trailers to the next request's headers,
    # which could forge the login, so a client that got an error gets no next request.
    if response.status >= 400:
        response.force_close()
        # aiohttp has already chosen its Connection header by now, so say it here.
        response.headers["Connection"] = "close"


def _check_phone_handlers() -> None:
    """Fail at start if a phone handler names a route that isn't remote (it would never run),
    or a remote rooms route has none (it would answer a phone with all the desktop sees)."""
    stray = set(PHONE_HANDLERS) - REMOTE_ALLOWED
    if stray:
        raise RouteRegistryError(f"phone handlers for routes that aren't remote: {sorted(stray)}")
    bare = {route for route in REMOTE_ALLOWED if route[1].startswith(ROOMS_PREFIX)}
    if bare - set(PHONE_HANDLERS):
        missing = sorted(bare - set(PHONE_HANDLERS))
        raise RouteRegistryError(f"remote rooms routes without a phone handler: {missing}")


_check_phone_handlers()


def route_names(app: web.Application) -> set[Route]:
    """Every (method, path) an app registers, HEAD left out (aiohttp adds it to each GET)."""
    return {
        (route.method, route.resource.canonical)
        for route in app.router.routes()
        if route.resource is not None and route.method != "HEAD"
    }

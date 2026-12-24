"""The phone door's request guard: Host, Tailscale identity, Origin, credential, lockout.

The door binds 127.0.0.1 like the local server, and `tailscale serve` forwards
the phone to it, so any local process or web page could reach it too. Every
request, in this order (a refusal is 403, 401 or 429 and closes the connection,
as does every reply of 400 or above, see app.py):

1. Host must be exactly the configured `<pc>.<tailnet>.ts.net`, with or without
   its public port. That blocks DNS rebinding and pages on other local ports.
2. Exactly one `Tailscale-User-Login` header, the one Serve adds, must equal the
   configured login (a doubled header is refused). Funnel traffic and tagged
   devices carry none, so an accidental Funnel is refused. A local process can
   fake it, which is why 4 still applies.
3. Origin, when sent, must be `https://<host>:<public port>`; every non-GET must send it.
4. The credential, in a header and never a cookie (cookies ignore ports, so
   audiohub's server on the same name would receive it): /api/remote/login-key
   needs a device token header (checked by its route), and every other /api
   route but login and pairing needs a phone page session token. A desktop
   session token is never one: the door has its own SessionAuth.
5. While the lockout runs, login, pairing and login keys answer 429.

No CORS header is ever sent. Copied in spirit from audiohub/phone/auth.py and
server/security/guards.py; the duplication is accepted (tools/console's design doc).
"""

import logging
from collections.abc import Awaitable, Callable

from aiohttp import web

from signal_console.phone import RemoteConfig
from signal_console.server.remote.limits import FailureLock
from signal_console.server.security import SESSION_TOKEN_HEADER, SessionAuth, secrets_match

IDENTITY_HEADER = "Tailscale-User-Login"
DEVICE_TOKEN_HEADER = "X-Console-Device"
API_PREFIX = "/api/"
LOGIN_PATH = "/api/login"
PAIR_PATH = "/api/remote/pair"
REMOTE_LOGIN_KEY_PATH = "/api/remote/login-key"
# Routes that take a key in the body instead of a session token, and count bad keys.
KEY_PATHS = frozenset({LOGIN_PATH, PAIR_PATH, REMOTE_LOGIN_KEY_PATH})
SAFE_METHODS = frozenset({"GET", "HEAD"})
HTTP_TOO_MANY = 429
# The desktop guard's words: the phone page says the way back in itself (in the app
# it signs in again by itself; in a browser it names `console phone link`).
NOT_SIGNED_IN = "not signed in"
LOCKED_OUT = "too many wrong keys; phone sign-in is locked for 10 minutes"
# The door's own 503s name their cause in this header, so the app can tell them
# from `tailscale serve`'s gateway errors (which carry none) and never reads one
# as "unpaired" (tools/phone-app console/ConsoleReplies.kt reads it).
PROBLEM_HEADER = "X-Console-Problem"
PAGE_NOT_BUILT = "page-not-built"
DEVICES_UNREADABLE = "devices-unreadable"
HTTP_UNAVAILABLE = 503
# How much of a refused Host or login header server.log shows (they hold no secret).
MAX_LOGGED_CHARS = 80

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]
Middleware = Callable[[web.Request, Handler], Awaitable[web.StreamResponse]]

log = logging.getLogger(__name__)


def build_phone_guard(config: RemoteConfig, sessions: SessionAuth, lock: FailureLock) -> Middleware:
    """Make the phone door's middleware.

    Args:
        config: The host, origin and login to accept.
        sessions: The phone door's own page sessions.
        lock: The shared bad-key lockout.

    Returns:
        An aiohttp middleware that runs the five checks above before any handler.
    """

    @web.middleware
    async def guard(request: web.Request, handler: Handler) -> web.StreamResponse:
        refusal = _refusal(request, config, sessions, lock)
        if refusal is not None:
            status, reason = refusal
            log.warning(
                "phone door refused %s %s: %s",
                request.method,
                repr(request.path[:MAX_LOGGED_CHARS]),
                reason,
            )
            return refuse(status, reason)
        return await handler(request)

    return guard


def refuse(status: int, reason: str) -> web.Response:
    """A JSON `{error}` refusal that closes the connection (no local path or command in it)."""
    response = web.json_response({"error": reason}, status=status)
    # Closing stops a refused client reusing the connection, e.g. to have an
    # unread body parsed as the next request.
    response.force_close()
    return response


def door_trouble(problem: str, reason: str) -> web.Response:
    """A 503 `{error}` for an API route, PROBLEM_HEADER set to `problem` (DEVICES_UNREADABLE)."""
    return web.json_response(
        {"error": reason}, status=HTTP_UNAVAILABLE, headers={PROBLEM_HEADER: problem}
    )


def _refusal(
    request: web.Request, config: RemoteConfig, sessions: SessionAuth, lock: FailureLock
) -> tuple[int, str] | None:
    # The first failing check, as (status, reason); None admits the request.
    if request.host not in config.allowed_hosts:
        _log_observed("Host", request.host)
        return 403, "this door only answers to the PC's Tailscale name"
    logins = request.headers.getall(IDENTITY_HEADER, [])
    login = ", ".join(logins) if logins else None
    # Not a secret, but the constant-time compare also fails (never raises) on a non-UTF-8 header.
    # A doubled header is refused: only Serve's single one counts.
    if len(logins) != 1 or not secrets_match(logins[0], config.login):
        _log_observed(IDENTITY_HEADER, login)
        return 403, "this door only answers to the owner's Tailscale login"
    origin = request.headers.get("Origin")
    if origin is not None and origin != config.origin:
        return 403, "cross-origin requests are refused"
    if origin is None and request.method not in SAFE_METHODS:
        return 403, "requests that change something must carry their Origin"
    if not request.path.startswith(API_PREFIX):
        return None  # the page and its files are public behind the checks above
    if request.path in KEY_PATHS:
        return (HTTP_TOO_MANY, LOCKED_OUT) if lock.is_locked() else None
    if not sessions.is_session_token(request.headers.get(SESSION_TOKEN_HEADER, "")):
        return 401, NOT_SIGNED_IN
    return None


def _log_observed(header: str, value: str | None) -> None:
    # What arrived, so server.log tells a typo in remote.json (a different value)
    # from Serve not sending the header at all (None). Never called with a token or key.
    shown = "none sent" if value is None else repr(value[:MAX_LOGGED_CHARS])
    log.warning("phone door: refused %s header: %s", header, shown)

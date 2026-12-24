"""Request-body and error-reply helpers shared by the routes: a JSON object body, 400 and 502."""

import json
from typing import Any

from aiohttp import web

from signal_console.agents import DaemonError

# How a daemon from before an op answers it.
UNKNOWN_OP = "unknown op"
NEWER_DAEMON = "This needs a newer sessions daemon. Restart it, then try again."


async def read_json_object(request: web.Request) -> dict[str, Any]:
    """The body as a JSON object.

    The bytes are parsed as JSON text (UTF-8) whatever charset the Content-Type
    names. request.json() would decode with that charset first, and a bogus
    one raises LookupError, which aiohttp answers with a 500.

    Raises:
        web.HTTPBadRequest: The body isn't JSON (or valid UTF-8), is nested too deep,
            or isn't an object.
        web.HTTPRequestEntityTooLarge: The body is over the app's size limit.
    """
    try:
        # A UnicodeDecodeError is a ValueError too. RecursionError: nested too deep to parse.
        body = json.loads(await request.read())
    except (ValueError, RecursionError) as error:
        raise bad_request(f"the body must be JSON ({error})") from error
    if not isinstance(body, dict):
        raise bad_request("the body must be a JSON object")
    return body


def bad_request(reason: str) -> web.HTTPBadRequest:
    """A 400 with a JSON {error} body, to raise."""
    return web.HTTPBadRequest(text=json.dumps({"error": reason}), content_type="application/json")


def bad_gateway(error: DaemonError) -> web.HTTPBadGateway:
    """A 502 with a JSON {error} body (only the words safe to show), to raise."""
    return web.HTTPBadGateway(
        text=json.dumps({"error": error.public_text()}), content_type="application/json"
    )


def is_unknown_op(error: DaemonError) -> bool:
    """Whether a daemon from before the op answered."""
    return str(error).startswith(UNKNOWN_OP)


def daemon_gateway(error: DaemonError) -> web.HTTPBadGateway:
    """A 502 for a failed daemon call, saying to restart a daemon too old to know the op."""
    return bad_gateway(DaemonError(NEWER_DAEMON) if is_unknown_op(error) else error)


# A helper: it serves no route. (registry.py)
ROUTES = ()

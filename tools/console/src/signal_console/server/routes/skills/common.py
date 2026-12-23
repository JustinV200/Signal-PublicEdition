"""Helpers the skill import and Approve routes share.

The import context, the import choices and refusal replies.
"""

import functools
import logging
from typing import Any

from aiohttp import web

from signal_console.server.routes.json_body import bad_request
from signal_console.server.routes.registry import Handler
from signal_console.server.services import SERVICES_KEY
from signal_console.skills import imports

log = logging.getLogger(__name__)
CONFLICT = 409
MAX_SOURCE_CHARS = 2000


def context_for(request: web.Request) -> imports.ImportContext:
    """The import context, read through the package attribute so tests can swap it."""
    return imports.default_context(request.app[SERVICES_KEY].daemon)


def import_choices(body: dict[str, Any]) -> imports.ImportRequest:
    """The `name` and `replace` choices from a body; 400 when either is the wrong type."""
    name, replace = body.get("name"), body.get("replace", False)
    if name is not None and not isinstance(name, str):
        raise bad_request("name must be a string")
    if not isinstance(replace, bool):
        raise bad_request("replace must be true or false")
    return imports.ImportRequest(name or None, replace)


def refusal(error: imports.ImportRefused) -> web.Response:
    """A 409 whose JSON body says why in words (see ImportRefused.payload)."""
    return web.json_response(error.payload(), status=CONFLICT)


def refusing(handler: Handler) -> Handler:
    """Wrap a skill route so a refusal, or a disk error, reaches the page as a 409 with a reason.

    An OSError (a locked file, a full disk, a folder that isn't there) would otherwise be
    a bare 500; only our words for it are sent, never the path or the system's text.
    """

    @functools.wraps(handler)
    async def wrapped(request: web.Request) -> web.StreamResponse:
        try:
            return await handler(request)
        except imports.ImportRefused as error:
            return refusal(error)
        except OSError as error:
            # No path in the log either: it can hold names an author chose.
            log.warning("Skill files: %s, errno %s", type(error).__name__, error.errno)
            reason = imports.os_error_words(error)
            return web.json_response(
                {"error": f"The skill files couldn't be used: {reason}."}, status=CONFLICT
            )

    return wrapped


def skill_name(value: Any) -> str:
    """A non-empty name string (skills/imports checks its shape); 400 for anything else."""
    if not isinstance(value, str) or not value:
        raise bad_request("name must be a skill name")
    return value


# A helper: it serves no route. (registry.py)
ROUTES = ()

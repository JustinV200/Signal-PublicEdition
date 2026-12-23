"""Settings > Models, pinning an abliterated model's file. PC only.

The sessions daemon checks the file; approving writes what it found into the settings.
No reply carries a local path.
"""

import asyncio
import logging

from aiohttp import web
from signal_jsonstate import StateFileError

from signal_console.agents import DaemonError, DaemonNotRunning
from signal_console.models import ChoiceRefused, is_local_model, remove_pin, write_pin
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY

log = logging.getLogger(__name__)

HTTP_CONFLICT = 409
ACTIONS = ("start", "stop", "approve", "unpin")
NOT_ANSWERING = "the sessions daemon isn't answering"
NOT_CHECKED = "Check the file first."
IN_USE = "the settings file is in use"


async def pin(request: web.Request) -> web.Response:
    """`{model, action, sha256?, uploader?}` -> `{ok: true}`; 409 with the reason."""
    body = await read_json_object(request)
    model, action = body.get("model"), body.get("action")
    if not is_local_model(model) or action not in ACTIONS:
        raise bad_request("model must be a local model and action a pin action")
    services = request.app[SERVICES_KEY]
    files = services.models
    try:
        if action == "unpin":
            await asyncio.to_thread(remove_pin, files.choices, model, lock=files.lock)
        elif action == "approve":
            entry = (await _ask(request, model, "result")).get("entry")
            if not isinstance(entry, dict):
                return _refused(NOT_CHECKED)
            await asyncio.to_thread(
                write_pin,
                files.choices,
                model,
                entry,
                sha256=body.get("sha256"),
                uploader=body.get("uploader"),
                lock=files.lock,
            )
        else:
            await _ask(request, model, action)
    except ChoiceRefused as error:
        return _refused(str(error))
    except (StateFileError, OSError) as error:
        log.warning("couldn't save a pin: %s", error)
        return _refused(IN_USE)
    await services.status.refresh(read_boards=False)
    return web.json_response({"ok": True})


async def _ask(request: web.Request, model: str, action: str) -> dict:
    """The daemon's `pin_check`; 502 when it can't answer or refuses."""
    try:
        reply = await request.app[SERVICES_KEY].daemon.call(
            "pin_check", {"model": model, "action": action}, start_if_down=False
        )
    except DaemonNotRunning as error:
        raise bad_gateway(DaemonError(NOT_ANSWERING)) from error
    except DaemonError as error:
        raise bad_gateway(error) from error
    return reply if isinstance(reply, dict) else {}


def _refused(words: str) -> web.Response:
    return web.json_response({"error": words}, status=HTTP_CONFLICT)


ROUTES = (RouteSpec("POST", "/api/models/pin", pin, LOCAL),)

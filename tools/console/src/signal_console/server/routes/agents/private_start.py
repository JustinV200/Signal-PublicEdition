"""POST /api/agent/private-start: the owner's private job (tools/sessions private mode).

Only the PC's own page may send it: what is typed would otherwise have left the PC already.
The body is rebuilt field by field, so no `sender` can ride along to the daemon.
"""

import json
from typing import Any

from aiohttp import web

from signal_console.agents import DaemonError, DaemonRefused
from signal_console.server.routes.agents.owner_start import (
    MAX_NAME_CHARS,
    MAX_PROMPT_CHARS,
    MAX_REPO_CHARS,
    REQUEST_PATTERN,
)
from signal_console.server.routes.controls.agents import AGENT_ID_PATTERN
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import REMOTE, RouteSpec
from signal_console.server.services import PC_PAGE, SERVICES_KEY

START_KEYS = frozenset({"request", "repo", "prompt", "name", "model", "allow"})
ALLOWABLE = ("shell", "web", "mail")
MAX_MODEL_CHARS = 200
PHONE_WORDS = "You can only start a private job at the PC."
NONSENSE_WORDS = "The sessions daemon sent an answer that made no sense."


def _text(body: dict[str, Any], field: str, limit: int, *, may_be_blank: bool = False) -> str:
    value = body.get(field, "" if may_be_blank else None)
    is_blank = isinstance(value, str) and not value.strip()
    if not isinstance(value, str) or len(value) > limit or (is_blank and not may_be_blank):
        raise bad_request(f"{field} must be some text of at most {limit} characters")
    return value


def _start_args(body: dict[str, Any]) -> dict[str, Any]:
    """`private_start`'s args.

    Raises:
        web.HTTPBadRequest: An unknown key or a bad value.
    """
    if body.keys() - START_KEYS:
        raise bad_request(f"only these can be sent: {', '.join(sorted(START_KEYS))}")
    request_id = body.get("request")
    if not isinstance(request_id, str) or not REQUEST_PATTERN.fullmatch(request_id):
        raise bad_request("request must be 32 lowercase hex characters")
    allow = body.get("allow", [])
    if not isinstance(allow, list) or not all(item in ALLOWABLE for item in allow):
        raise bad_request(f"allow may only hold {', '.join(ALLOWABLE)}")
    args = {
        "request": request_id,
        "repo": _text(body, "repo", MAX_REPO_CHARS),
        "prompt": _text(body, "prompt", MAX_PROMPT_CHARS),
        "model": _text(body, "model", MAX_MODEL_CHARS),
        "allow": allow,
    }
    name = _text(body, "name", MAX_NAME_CHARS, may_be_blank=True)
    return args | {"name": name} if name.strip() else args


async def private_start(request: web.Request) -> web.Response:
    """`{request, repo, prompt, model, name?, allow?}` -> `{agent}`.

    Raises:
        web.HTTPConflict: The daemon refused, in its words; nothing was started.
        web.HTTPBadGateway: No usable answer; sending the same request again is safe.
    """
    services = request.app[SERVICES_KEY]
    if services.page != PC_PAGE:  # first: the phone's body is never even read
        raise web.HTTPForbidden(
            text=json.dumps({"error": PHONE_WORDS}), content_type="application/json"
        )
    args = _start_args(await read_json_object(request))
    try:
        reply = await services.daemon.call("private_start", args)
    except DaemonRefused as error:
        raise web.HTTPConflict(
            text=json.dumps({"error": error.public_text()}),
            content_type="application/json",
        ) from error
    except DaemonError as error:
        raise bad_gateway(error) from error
    agent = reply.get("id") if isinstance(reply, dict) else None
    if not (isinstance(agent, str) and AGENT_ID_PATTERN.fullmatch(agent)):
        raise bad_gateway(DaemonError(NONSENSE_WORDS))
    services.bridge.refresh_tree()
    return web.json_response({"agent": agent})


ROUTES = (RouteSpec("POST", "/api/agent/private-start", private_start, REMOTE),)

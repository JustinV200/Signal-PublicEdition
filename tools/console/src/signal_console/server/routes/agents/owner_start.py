"""Starting a manager without the room mark: POST /api/agent/owner-start and .../result.

The sessions daemon shows an Allow window on the PC for `owner_start`, and `owner_start_result`
says how it went. Both routes refuse every page but the PC's own, because the click has to happen
there. They're still door `remote`, so the phone is told why instead of getting a bare 404.

Each request makes at most one daemon call. The page sends again (same `request` id) after a
lost reply, so this file never retries. 409 means the daemon refused the call: from
`owner-start` that means nothing was started, but from `/result` it says nothing about whether
the manager started. 502 means the outcome isn't known.
"""

import json
import logging
import re
from typing import Any

from aiohttp import web

from signal_console.agents import DaemonError, DaemonRefused
from signal_console.server.routes.controls.agents import AGENT_ID_PATTERN
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import REMOTE, RouteSpec
from signal_console.server.services import PC_PAGE, SERVICES_KEY, Services

log = logging.getLogger(__name__)

PHONE_WORDS = (
    "You can only start this kind of manager at the PC, because you have to click Allow there."
)
NONSENSE_WORDS = "The sessions daemon sent an answer that made no sense."
UNREACHABLE_WORDS = "The sessions daemon couldn't be reached."

REQUEST_PATTERN = re.compile(r"[0-9a-f]{32}")
START_KEYS = frozenset({"request", "repo", "prompt", "name", "kind"})
KINDS = ("code", "life", "read")
# Tuples, not sets: a reply's value may be unhashable (a list), and `in` must not raise on it.
STATES = ("asking", "started", "denied", "failed", "unknown")
REASONS = ("denied", "no_answer", "no_window")
MAX_REPO_CHARS = 400
MAX_PROMPT_CHARS = 2000
MAX_NAME_CHARS = 60
MAX_ERROR_CHARS = 500


def refuse_away_from_pc(services: Services) -> None:
    """403 unless this app serves the PC's own page (anything else counts as the phone).

    Raises:
        web.HTTPForbidden: With PHONE_WORDS as `{error}`.
    """
    if services.page != PC_PAGE:
        raise web.HTTPForbidden(
            text=json.dumps({"error": PHONE_WORDS}), content_type="application/json"
        )


def _only_keys(body: dict[str, Any], allowed: frozenset[str]) -> None:
    """400 on any other key, so `room_text` or `sender` can't ride along to the daemon."""
    if body.keys() - allowed:
        raise bad_request(f"only these can be sent: {', '.join(sorted(allowed))}")


def _checked_request(value: Any) -> str:
    """The request id the page made, or a 400."""
    if not isinstance(value, str) or not REQUEST_PATTERN.fullmatch(value):
        raise bad_request("request must be 32 lowercase hex characters")
    return value


def _checked_text(value: Any, field: str, limit: int) -> str:
    """A non-blank string of at most `limit` characters, exactly as sent, or a 400."""
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise bad_request(f"{field} must be some text of at most {limit} characters")
    return value


def _start_args(body: dict[str, Any]) -> dict[str, str]:
    """`owner_start`'s args: only the keys given, nothing reworded (the window shows them).

    Raises:
        web.HTTPBadRequest: An unknown key or a bad value.
    """
    _only_keys(body, START_KEYS)
    args = {
        "request": _checked_request(body.get("request")),
        "repo": _checked_text(body.get("repo"), "repo", MAX_REPO_CHARS),
        "prompt": _checked_text(body.get("prompt"), "prompt", MAX_PROMPT_CHARS),
    }
    if "name" in body:
        name = body["name"]
        if not isinstance(name, str) or len(name) > MAX_NAME_CHARS:
            raise bad_request(f"name must be at most {MAX_NAME_CHARS} characters")
        if name.strip():  # a blank name is left to the daemon to choose
            args["name"] = name
    if "kind" in body:
        if body["kind"] not in KINDS:
            raise bad_request(f"kind must be one of {', '.join(KINDS)}")
        args["kind"] = body["kind"]
    return args


def _page_reply(reply: Any, op: str, request_id: str) -> dict[str, Any] | None:
    """The daemon's reply rebuilt field by field, or None when it makes no sense."""
    if not isinstance(reply, dict) or reply.get("request") != request_id:
        return None
    state, agent, error = reply.get("state"), reply.get("agent"), reply.get("error")
    if not (isinstance(agent, str) and AGENT_ID_PATTERN.fullmatch(agent)):
        agent = None
    # Only a result can find that no manager came of a request; a start always has a state.
    if state not in STATES or (state == "unknown" and op == "owner_start"):
        return None
    if state == "started" and agent is None:
        return None
    reason = reply.get("reason")
    return {
        "request": request_id,
        "state": state,
        "reason": reason if state == "denied" and reason in REASONS else None,
        "agent": agent,
        "error": error[:MAX_ERROR_CHARS] if isinstance(error, str) else "",
    }


async def _ask_daemon(services: Services, op: str, args: dict[str, str]) -> web.Response:
    """One daemon call and the page's answer to it.

    Raises:
        web.HTTPConflict: The daemon refused, in its words.
        web.HTTPBadGateway: No usable answer, so the outcome isn't known.
    """
    try:
        reply = await services.daemon.call(op, args)
    except DaemonRefused as error:
        raise web.HTTPConflict(
            text=json.dumps({"error": error.public_text()}), content_type="application/json"
        ) from error
    except DaemonError as error:
        raise bad_gateway(error) from error
    except OSError as error:
        # The OS text can name local paths, so the page gets fixed words.
        log.warning("%s: %s", op, error)
        raise bad_gateway(DaemonError(UNREACHABLE_WORDS)) from error
    answer = _page_reply(reply, op, args["request"])
    if answer is None:
        raise bad_gateway(DaemonError(NONSENSE_WORDS))
    if answer["state"] == "started":
        services.bridge.refresh_tree()
    return web.json_response(answer)


async def owner_start(request: web.Request) -> web.Response:
    """`{request, repo, prompt, name?, kind?}` -> `{request, state, reason, agent, error}`."""
    services = request.app[SERVICES_KEY]
    refuse_away_from_pc(services)  # first: the phone's body is never even read
    args = _start_args(await read_json_object(request))
    return await _ask_daemon(services, "owner_start", args)


async def owner_start_result(request: web.Request) -> web.Response:
    """`{request}` -> the same reply as owner_start: how that request went."""
    services = request.app[SERVICES_KEY]
    refuse_away_from_pc(services)
    body = await read_json_object(request)
    _only_keys(body, frozenset({"request"}))
    args = {"request": _checked_request(body.get("request"))}
    return await _ask_daemon(services, "owner_start_result", args)


ROUTES = (
    RouteSpec("POST", "/api/agent/owner-start", owner_start, REMOTE),
    RouteSpec("POST", "/api/agent/owner-start/result", owner_start_result, REMOTE),
)

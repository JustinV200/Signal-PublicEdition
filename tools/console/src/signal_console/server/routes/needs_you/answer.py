"""POST /api/needs-you/answer {ref, value} (door: local): answer one wait that asks.

Replies 200 `{ref, outcome, agent, queued, note_ref}`: `outcome` is `sent` (to the agent that
logged it), `agent_gone`, `daemon_down` or `no_agent` (these three keep the answer on the
wait and log a heads-up, `note_ref`), or `applied` (a jobhunt question, saved to profile.md).
A wait that's missing, closed, takes no answer or doesn't
fit the answer is a 400 `{error}` in the library's words; an unreadable or unwritable brief is a
502. Writes one `answered W12 (...)` activity row (refs and ids only, never titles or answers).
"""

import dataclasses

from aiohttp import web

from signal_console.agents import PHONE_VIA
from signal_console.needs_you import AnswerOutcome, AnswerRequest, answer_item
from signal_console.owner import DEFAULT_OWNER_NAME, read_owner_name
from signal_console.paths import ENV_FILE_PATH
from signal_console.server.routes.json_body import read_json_object
from signal_console.server.routes.needs_you.checks import (
    PATH,
    brief_context,
    checked_ref,
    checked_value,
    guarded,
    now_local,
)
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import PHONE_PAGE, SERVICES_KEY


def _owner() -> str:
    try:
        return read_owner_name(ENV_FILE_PATH)
    except OSError:
        return DEFAULT_OWNER_NAME


def _words(outcome: AnswerOutcome) -> str:
    """`answered W12 (sent to mgr-jobs)` or `answered W12 (kept: H9)`: refs and ids only."""
    if outcome.outcome == "sent":
        return f"answered {outcome.ref} (sent to {outcome.agent})"
    if outcome.outcome == "applied":
        return f"answered {outcome.ref} (saved for jobhunt)"
    return f"answered {outcome.ref} (kept: {outcome.note_ref or 'on the wait'})"


async def post_answer(request: web.Request) -> web.Response:
    """`{ref, value}` -> the outcome, after the answer is stored and delivered."""
    body = await read_json_object(request)
    services = request.app[SERVICES_KEY]
    answer = AnswerRequest(
        checked_ref(body.get("ref")),
        checked_value(body.get("value")),
        PHONE_VIA if services.page == PHONE_PAGE else None,
        now_local(),
        _owner(),
    )
    outcome = await guarded(
        lambda: answer_item(services.brief_paths, services.daemon, answer), "written"
    )
    brief_context(request).activity.record("answered", _words(outcome))
    return web.json_response(dataclasses.asdict(outcome))


ROUTES = (RouteSpec("POST", f"{PATH}/answer", post_answer, LOCAL),)

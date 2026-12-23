"""POST /api/question/answer (door: remote): answer or skip an agent's waiting question (plan D8).

The page and the phone both answer here. The daemon decides who got there first: a
question already answered elsewhere (text, the dialog, the other door) replies
`{answered: false}`, a stale card. Every page then drops the card when the daemon's
`question_resolved` event arrives (agents/bridge), so this route publishes nothing itself.
A daemon refusal (an answer that doesn't fit the question) is a 400 `{error}` with its words;
an unreachable or failing daemon is a 502.
"""

import re
from typing import Any

from aiohttp import web

from signal_console.agents import DaemonError, DaemonRefused
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import REMOTE, RouteSpec
from signal_console.server.services import SERVICES_KEY

# The daemon's question ids: "q-" and 8 hex digits (it checks them too).
QUESTION_ID_PATTERN = re.compile(r"q-[0-9a-f]{8}")
# The daemon's caps (its answer_question op), checked here so a 400 says why.
MAX_ANSWERS = 10
MAX_TEXT_CHARS = 2000


def _checked_answers(value: Any) -> dict[str, str]:
    """The `answers` object: 1 to MAX_ANSWERS question -> answer pairs; else 400."""
    if not isinstance(value, dict) or not 1 <= len(value) <= MAX_ANSWERS:
        raise bad_request(f"answers must hold 1 to {MAX_ANSWERS} answers")
    for key, answer in value.items():
        if not isinstance(answer, str) or not answer.strip():
            raise bad_request("every answer must be non-blank text")
        if len(key) > MAX_TEXT_CHARS or len(answer) > MAX_TEXT_CHARS:
            raise bad_request(f"a question or answer is longer than {MAX_TEXT_CHARS} characters")
    return value


async def answer(request: web.Request) -> web.Response:
    """`{id, answers}` or `{id, skipped: true}` -> `{answered}` (false once ended)."""
    body = await read_json_object(request)
    question_id = body.get("id")
    if not isinstance(question_id, str) or not QUESTION_ID_PATTERN.fullmatch(question_id):
        raise bad_request("id must be a question id")
    if (body.get("skipped") is True) == ("answers" in body):
        raise bad_request("send either answers or skipped: true")
    answers = _checked_answers(body["answers"]) if "answers" in body else None
    try:
        result = await request.app[SERVICES_KEY].daemon.answer_question(
            question_id, answers, skipped=answers is None
        )
    except DaemonError as error:
        # A refusal (an answer that doesn't fit the question) is the sender's to fix: 400.
        raise (
            bad_request(error.public_text())
            if isinstance(error, DaemonRefused)
            else bad_gateway(error)
        ) from error
    return web.json_response({"answered": bool(result.get("answered"))})


ROUTES = (RouteSpec("POST", "/api/question/answer", answer, REMOTE),)

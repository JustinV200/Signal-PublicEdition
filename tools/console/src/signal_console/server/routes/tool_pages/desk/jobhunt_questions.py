"""The job hunt page's needs-info question routes (door: local, never the phone's).

Answers are untrusted text; each is checked and capped before `jobhunt questions` runs.
Errors: 400 `{error}` for a bad body or a refusal (the CLI's words), 502 `{error}` when the
CLI fails. Success writes one activity row holding ids only, never question or answer text.

- `GET  /api/tools/jobhunt/questions`: 200 `{available: true, questions, retry, skipped,
  unregistered, answered, unreadable, csv_error, next_run, task, paused}` (`jobhunt questions
  list --json`); 200 `{available: false, words}` when this edition has no questions CLI.
- `POST /api/tools/jobhunt/questions/answer {id, value, replace?}`: saves the answer to
  profile.md; 200 the same view plus `result` and `warnings`; 409 `{error, conflict: {id, old,
  new}}` when profile.md has a different answer (resend with `replace: true` to swap it).
- `POST /api/tools/jobhunt/questions/skip {url}`: 200 the view plus `result` and `warnings`.
"""

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import context_for, json_error
from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.desk import (
    AnswerConflict,
    SettingsRefused,
    answer_question,
    is_available,
    read_questions,
    skip_application,
)

TOOL = "jobhunt"
NOT_AVAILABLE = "This edition's job runner has no questions CLI yet."


def _failure(error: Exception) -> web.HTTPException:
    """409 for a conflict, 400 for a bad body or a refusal (its words), else 502."""
    if isinstance(error, AnswerConflict):
        conflict = {"id": error.qid, "old": error.old, "new": error.new}
        return json_error(web.HTTPConflict, error.words, conflict=conflict)
    if isinstance(error, SettingsRefused):
        return bad_request(error.words)
    if isinstance(error, ToolReadError):
        return json_error(web.HTTPBadGateway, error.words)
    return bad_request(str(error))


async def get_questions(request: web.Request) -> web.Response:
    """The open questions, or `{available: false, words}` when there is no questions CLI."""
    ctx = context_for(request, TOOL)
    if not is_available(ctx.repo_root):
        return web.json_response({"available": False, "words": NOT_AVAILABLE})
    try:
        view = await read_questions()
    except ToolReadError as error:
        raise _failure(error) from error
    return web.json_response({"available": True, **view})


async def post_answer(request: web.Request) -> web.Response:
    """`{id, value, replace?}` -> the view after saving the answer."""
    body = await read_json_object(request)
    ctx = context_for(request, TOOL)
    try:
        reply = await answer_question(body.get("id"), body.get("value"), body.get("replace", False))
    except (ValueError, ToolReadError) as error:
        raise _failure(error) from error
    ctx.activity.record("answer", f"answered {body['id']}")  # a valid id, or it would have raised
    return web.json_response(reply)


async def post_skip(request: web.Request) -> web.Response:
    """`{url}` -> the view after skipping that application."""
    body = await read_json_object(request)
    ctx = context_for(request, TOOL)
    try:
        reply = await skip_application(body.get("url"))
    except (ValueError, ToolReadError) as error:
        raise _failure(error) from error
    ctx.activity.record("skip", "skipped an application")
    return web.json_response(reply)


ROUTES = (
    RouteSpec("GET", f"/api/tools/{TOOL}/questions", get_questions, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/questions/answer", post_answer, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/questions/skip", post_skip, LOCAL),
)

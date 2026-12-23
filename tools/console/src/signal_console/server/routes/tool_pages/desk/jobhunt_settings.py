"""The job hunt page's settings, notes and attachment routes (door: local).

All answer 400 `{error}` for a bad body or a refusal (the words), 502 `{error}` when the
`jobhunt` CLI fails, and write an activity row on success.

- `GET  /api/tools/jobhunt/run-settings`: the page's data (`jobhunt show --json`), with
  `available: true`; `{available: false, words}` when this edition has no settings CLI.
- `POST /api/tools/jobhunt/run-settings {schedule?, pause?, run?, scan?}`: saves; answers
  the show JSON.
- `POST /api/tools/jobhunt/notes {text, file?}`, `.../notes/remove {id}`: `{notes,
  notes_unreadable}`.
- `POST /api/tools/jobhunt/attachment?name=<file name>`: raw bytes (up to 5 MB, streamed, not
  read through the app's 64 KB body limit); answers `{file}`; 413 when too large.
"""

import json

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import context_for, json_error
from signal_console.server.schedule_events import schedules_changed
from signal_console.server.services import SERVICES_KEY
from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.desk import (
    MAX_ATTACH_BYTES,
    AttachRefused,
    AttachTooLarge,
    SettingsRefused,
    add_note,
    is_available,
    read_settings,
    remove_note,
    safe_name,
    save_attachment,
    save_settings,
)

TOOL = "jobhunt"
NOT_AVAILABLE = "This edition's job runner has no settings CLI yet."
ATTACH_FOLDER = ("life", "areas", "job-search", "attachments")


def _failure(error: Exception) -> web.HTTPException:
    """400 for a bad body or a refusal (its words), else 502."""
    if isinstance(error, SettingsRefused):
        return bad_request(error.words)
    if isinstance(error, ToolReadError):
        return json_error(web.HTTPBadGateway, error.words)
    return bad_request(str(error))


async def get_run_settings(request: web.Request) -> web.Response:
    """The page's data, or `{available: false, words}` when there is no settings CLI."""
    ctx = context_for(request, TOOL)
    if not is_available(ctx.repo_root):
        return web.json_response({"available": False, "words": NOT_AVAILABLE})
    try:
        shown = await read_settings(ctx)
    except ToolReadError as error:
        raise _failure(error) from error
    return web.json_response({"available": True, **shown})


async def post_run_settings(request: web.Request) -> web.Response:
    """`{schedule?, pause?, run?, scan?}` -> the show JSON after saving."""
    body = await read_json_object(request)
    ctx = context_for(request, TOOL)
    try:
        shown = await save_settings(ctx, body)
    except (ValueError, ToolReadError) as error:
        raise _failure(error) from error
    ctx.activity.record("settings", "run settings saved")
    schedules_changed(request.app[SERVICES_KEY], TOOL)  # run times are jobhunt's schedule rows
    return web.json_response(shown)


async def post_note(request: web.Request) -> web.Response:
    """`{text, file?}` -> `{notes, notes_unreadable}`."""
    body = await read_json_object(request)
    ctx = context_for(request, TOOL)
    try:
        reply = await add_note(ctx, body.get("text"), body.get("file"))
    except (ValueError, ToolReadError) as error:
        raise _failure(error) from error
    ctx.activity.record("note", "note sent to jobhunt")
    return web.json_response(reply)


async def post_note_remove(request: web.Request) -> web.Response:
    """`{id}` -> `{notes, notes_unreadable}`."""
    body = await read_json_object(request)
    ctx = context_for(request, TOOL)
    try:
        reply = await remove_note(ctx, body.get("id"))
    except (ValueError, ToolReadError) as error:
        raise _failure(error) from error
    ctx.activity.record("note", "note removed")
    return web.json_response(reply)


async def post_attachment(request: web.Request) -> web.Response:
    """The raw body, saved under `?name=` -> `{file}`.

    Streams `request.content`: `read()` would stop at the app's 64 KB limit.
    """
    ctx = context_for(request, TOOL)
    try:
        name = safe_name(request.query.get("name", ""), ctx.now().date())
        folder = ctx.repo_root.joinpath(*ATTACH_FOLDER)
        saved = await save_attachment(request.content, request.content_length, name, folder)
    except AttachTooLarge as error:
        raise web.HTTPRequestEntityTooLarge(
            max_size=MAX_ATTACH_BYTES,
            actual_size=request.content_length or 0,
            text=json.dumps({"error": str(error)}),
            content_type="application/json",
        ) from error
    except AttachRefused as error:
        raise bad_request(str(error)) from error
    ctx.activity.record("note", f"attached {saved}")
    return web.json_response({"file": saved})


ROUTES = (
    RouteSpec("GET", f"/api/tools/{TOOL}/run-settings", get_run_settings, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/run-settings", post_run_settings, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/notes", post_note, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/notes/remove", post_note_remove, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/attachment", post_attachment, LOCAL),
)

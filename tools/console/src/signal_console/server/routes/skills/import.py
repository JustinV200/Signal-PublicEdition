"""Skill import routes: import into quarantine, list and discard waiting imports (door: local).

Import, review and Approve are desktop only (plan D9): the phone door never has
them. A refusal is a 409 whose JSON body says why in words (and, for a name
clash, whether replacing is offered); see skills/imports.
"""

from pathlib import Path

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.skills.common import (
    MAX_SOURCE_CHARS,
    context_for,
    import_choices,
    refusing,
    skill_name,
)
from signal_console.skills import imports

IMPORT_KINDS = ("folder", "git")


@refusing
async def import_skill(request: web.Request) -> web.Response:
    """`{kind: "folder"|"git", source, name?, replace?}` -> the pending import's summary."""
    body = await read_json_object(request)
    kind, source = body.get("kind"), body.get("source")
    if kind not in IMPORT_KINDS:
        raise bad_request('kind must be "folder" or "git"')
    if not isinstance(source, str) or not 0 < len(source) <= MAX_SOURCE_CHARS:
        raise bad_request("source must be a folder path or a git URL")
    choices = import_choices(body)
    context = context_for(request)
    if kind == "folder":
        summary = await imports.import_folder(context, Path(source), choices)
    else:
        summary = await imports.import_git(context, source, choices)
    return web.json_response(summary)


@refusing
async def pending(request: web.Request) -> web.Response:
    """`{pending: [record, ...]}`: the imports waiting for Approve ("Not approved")."""
    return web.json_response({"pending": await imports.list_pending(context_for(request))})


@refusing
async def discard(request: web.Request) -> web.Response:
    """`{name}` -> `{removed}`: delete a waiting import."""
    name = skill_name((await read_json_object(request)).get("name"))
    removed = await imports.discard(context_for(request), name)
    return web.json_response({"removed": removed})


ROUTES = (
    RouteSpec("POST", "/api/skills/import", import_skill, LOCAL),
    RouteSpec("GET", "/api/skills/pending", pending, LOCAL),
    RouteSpec("POST", "/api/skills/discard", discard, LOCAL),
)

"""Skill review and Approve routes (door: local; plan D9, spec 7.5a).

POST /api/skills/review hashes a waiting import and returns it in full.
POST /api/skills/approve only asks for the desktop Allow/Deny dialog; the
install happens in skills/imports after Allow there, so an agent that drives
the page can raise the dialog but can't answer it.
"""

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.skills.common import context_for, refusing, skill_name
from signal_console.skills import imports


@refusing
async def review(request: web.Request) -> web.Response:
    """`{name}` -> the review (every file, the snapshot hash, a diff on a re-import)."""
    name = skill_name((await read_json_object(request)).get("name"))
    return web.json_response(await imports.open_review(context_for(request), name))


@refusing
async def approve(request: web.Request) -> web.Response:
    """`{name, digest}` -> `{installed, name | reason}`; a 409 when refused or changed."""
    body = await read_json_object(request)
    name, digest = skill_name(body.get("name")), body.get("digest")
    if not isinstance(digest, str) or not digest:
        raise bad_request("digest must be the reviewed snapshot hash")
    return web.json_response(await imports.approve(context_for(request), name, digest))


ROUTES = (
    RouteSpec("POST", "/api/skills/review", review, LOCAL),
    RouteSpec("POST", "/api/skills/approve", approve, LOCAL),
)

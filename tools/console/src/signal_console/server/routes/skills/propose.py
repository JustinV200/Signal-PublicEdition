"""`POST /api/local/skills/propose {folder, name?, replace?}` (door: local, local key only).

`console skills propose` uses it: a session submits a skill folder it drafted. It goes
through the same folder import as the page's Import and waits under "Not approved" for
the desktop-dialog Approve. The local key already opens a full page session, so this
route adds no power.
"""

from pathlib import Path

from aiohttp import web

from signal_console.local_api import SKILLS_PROPOSE_PATH
from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.skills.common import (
    MAX_SOURCE_CHARS,
    context_for,
    import_choices,
    refusing,
)
from signal_console.server.services import SERVICES_KEY
from signal_console.skills import imports


@refusing
async def propose(request: web.Request) -> web.Response:
    """`{folder, name?, replace?}` -> the pending import's summary; the feed gets a note."""
    body = await read_json_object(request)
    folder = body.get("folder")
    if not isinstance(folder, str) or not 0 < len(folder) <= MAX_SOURCE_CHARS:
        raise bad_request("folder must be the skill folder's full path")
    summary = await imports.import_folder(context_for(request), Path(folder), import_choices(body))
    # The name already matched [a-z0-9-]{1,64}, so it is safe in the note.
    request.app[SERVICES_KEY].events.note(
        f"A session submitted the skill '{summary['name']}'. "
        "It's under Not approved in Settings > Skills."
    )
    return web.json_response(summary)


ROUTES = (RouteSpec("POST", SKILLS_PROPOSE_PATH, propose, LOCAL),)

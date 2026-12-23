"""POST /api/rooms/{room}/skill-import: send a reviewed waiting import into a room.

It reads the same quarantine as the Skills page's Approve and asks for the same reviewed hash.
The daemon gets the quarantine's folder; the import is discarded once the daemon has it.
"""

import asyncio
import logging
from functools import partial
from typing import Any

from aiohttp import web

from signal_console.rooms import RoomsError, flag_field, hex_field, text_field
from signal_console.rooms.actions import Action, Call
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.rooms.common import rooms_route
from signal_console.server.routes.rooms.writes.common import answer
from signal_console.server.routes.skills.common import context_for
from signal_console.skills import imports

# TODO: `imports` doesn't export the folder's name; take it from there once it does.
from signal_console.skills.imports.pending import FILES_DIR

MAX_NAME_CHARS = 64
CHANGED_WORDS = "The skill changed since you reviewed it. Review it again."
UNUSABLE_WORDS = "The waiting import couldn't be read. Open Skills and look at it again."

log = logging.getLogger(__name__)


async def _import(context: imports.ImportContext, call: Call) -> dict[str, Any]:
    name = text_field(call.body, "name", MAX_NAME_CHARS)
    digest = hex_field(call.body, "digest")
    body = {"room": call.room, "name": name, "digest": digest}
    if "replace" in call.body and flag_field(call.body, "replace"):
        body["replace"] = True
    try:
        record, snapshot = await asyncio.to_thread(context.pending.read, name)
        if not digest == record.reviewed_digest == snapshot.digest:
            raise await _changed(context, name, CHANGED_WORDS)
        body["folder"] = str((context.pending.root / name / FILES_DIR).resolve())
        try:
            await call.write("/skills/import", body)
        except RoomsError as error:
            if error.code != "skill_changed":
                raise
            raise await _changed(context, name, error.words) from None
    except imports.ImportRefused as error:  # nothing waiting under the name, or it broke a rule
        raise RoomsError(409, "refused", str(error)) from None
    except OSError as error:  # its text can hold a path
        log.warning("skill-import: %s", type(error).__name__)
        raise RoomsError(409, "refused", UNUSABLE_WORDS) from None
    await _discard(context, name, digest)
    return {}


async def _changed(context: imports.ImportContext, name: str, words: str) -> RoomsError:
    """The 409 `skill_changed` with the review again, which records the new hash as seen."""
    review = await imports.open_review(context, name)
    return RoomsError(409, "skill_changed", words, extra={"review": review})


async def _discard(context: imports.ImportContext, name: str, digest: str) -> None:
    """Drop the sent import, but not one imported over it meanwhile. A failure is only logged."""
    try:
        await asyncio.to_thread(context.pending.remove, name, digest)
    except (imports.ImportRefused, OSError) as error:
        log.warning("skill-import: couldn't discard the import: %s", type(error).__name__)


TAIL = "{room}/skill-import"
FIELDS = frozenset({"name", "digest", "replace"})


@rooms_route
async def post_skill_import(request: web.Request) -> web.Response:
    """The action, with this server's import context."""
    run = partial(_import, context_for(request))
    return await answer(request, Action(TAIL, FIELDS, run, ("skills",)))


ROUTES = (RouteSpec("POST", f"/api/rooms/{TAIL}", post_skill_import, LOCAL),)

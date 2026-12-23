"""Make one with Claude: POST /api/skills/make and /make/stop (door: local; plan D11, spec 7.5a).

Checks `skill-creator` is installed (a 409 in words when it isn't), sends main the
framed scratch run like any typed request, then watches the tree in the background
(skills/make). The outcome is a note in the feed; a finished draft is under "Not
approved" and installs only through the usual Approve dialog. `/make/stop` removes the
scratch manager of a run the owner gave up on (the watch then frees the slot).
"""

import asyncio
import logging

from aiohttp import web

from signal_console.agents import DaemonError, RequestError
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.skills.common import CONFLICT, context_for, refusing
from signal_console.server.services import SERVICES_KEY
from signal_console.skills import make
from signal_console.skills.imports import ImportContext

log = logging.getLogger(__name__)
BUSY = "A skill is already being made. Wait for it to finish."
NOT_SCRATCH = "That isn't a skill being made, so it wasn't stopped."
UNEXPECTED = "Making the skill stopped unexpectedly; see the server log."
# Strong references to running watches, so they aren't garbage-collected.
_WATCHES: set[asyncio.Task[None]] = set()
# Held from the POST until its watch ends: one make at a time.
_SLOT = asyncio.Lock()


@refusing
async def make_skill(request: web.Request) -> web.Response:
    """`{idea}` -> 202 `{id}` once main has the request; the outcome arrives as a feed note."""
    idea = (await read_json_object(request)).get("idea")
    if not isinstance(idea, str) or not 0 < len(idea.strip()) <= make.MAX_IDEA_CHARS:
        raise bad_request(f"idea must be text of 1 to {make.MAX_IDEA_CHARS} characters")
    # Taken before the first await below (an unlocked Lock doesn't yield), so two quick
    # POSTs can't both pass; every path that doesn't start a watch gives it back.
    if _SLOT.locked():
        return web.json_response({"error": BUSY}, status=CONFLICT)
    await _SLOT.acquire()
    started = False
    try:
        context, services = context_for(request), request.app[SERVICES_KEY]
        rows = await asyncio.to_thread(context.catalog_rows)
        framed = make.make_request(idea.strip(), rows)
        known = await make.scratch_ids(services.daemon)
        message_id = services.dispatcher.submit(framed)
        watch = asyncio.create_task(_watch(request, context, known))
        started = True
    except make.MakeRefused as error:
        return web.json_response({"error": str(error)}, status=CONFLICT)
    except RequestError as error:
        raise bad_request(str(error)) from error
    except DaemonError as error:
        raise bad_gateway(error) from error
    finally:
        if not started:
            _SLOT.release()
    _WATCHES.add(watch)
    watch.add_done_callback(_WATCHES.discard)
    watch.add_done_callback(lambda _done: _SLOT.release())
    return web.json_response({"id": message_id}, status=202)


async def stop_make(request: web.Request) -> web.Response:
    """`{agent}` -> `{stopped: true}`: remove the scratch manager a Make one run uses.

    Only a scratch manager can be removed here (never a normal one); c05's watch then
    sees it gone, tells the feed and frees the one-make slot.
    """
    agent = (await read_json_object(request)).get("agent")
    if not isinstance(agent, str) or not agent:
        raise bad_request("agent must be the scratch manager's id")
    daemon = request.app[SERVICES_KEY].daemon
    try:
        if agent not in await make.scratch_ids(daemon):
            return web.json_response({"error": NOT_SCRATCH}, status=CONFLICT)
        await daemon.call("remove_agent", {"id": agent})
    except DaemonError as error:
        raise bad_gateway(error) from error
    return web.json_response({"stopped": True})


async def _watch(request: web.Request, context: ImportContext, known: frozenset[str]) -> None:
    """Follow the run to its end and tell the feed how it went."""
    services = request.app[SERVICES_KEY]
    try:
        outcome = await make.watch_make(services.daemon, context, known)
        services.events.note(outcome.text)
    except Exception:  # noqa: BLE001 (a background task: log it, tell the owner, never vanish)
        log.exception("Make one's watch failed")
        services.events.note(UNEXPECTED)


async def cancel_watches(app: web.Application) -> None:
    """App shutdown: stop any running watch and wait for it, so none outlives the server."""
    watches = list(_WATCHES)
    for watch in watches:
        watch.cancel()
    await asyncio.gather(*watches, return_exceptions=True)


ROUTES = (
    RouteSpec("POST", "/api/skills/make", make_skill, LOCAL),
    RouteSpec("POST", "/api/skills/make/stop", stop_make, LOCAL),
)

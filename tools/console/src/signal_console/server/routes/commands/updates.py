"""The public edition's update routes (spec 10): /api/updates and its check, apply, undo, prompt.

All are 404 outside the public edition (the edition gate), and all sit behind the
local app's guard (Host, Origin and X-Console-Token checked), never on the phone door.
Apply and undo stream their log as NDJSON like /api/setup/run: `{"line"}` per
line, then `{"exit"}` (0 worked, 1 didn't). The update itself runs in a worker
thread, and finishes even if the page goes away.
"""

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable

from aiohttp import web

from signal_console.server.routes.commands.ndjson import Send, close_ndjson, open_ndjson
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY
from signal_console.updates import UpdateBusy, UpdateService

UNEXPECTED_WORDS = "The update hit an unexpected error; see the server log."

log = logging.getLogger(__name__)


def _service(request: web.Request) -> UpdateService:
    """The update service, or a 404 outside the public edition."""
    service = request.app[SERVICES_KEY].updates
    if not service.is_available():
        raise web.HTTPNotFound()
    return service


async def get_updates(request: web.Request) -> web.Response:
    """200 with the update state (see UpdateService.view)."""
    service = _service(request)
    return web.json_response(await asyncio.to_thread(service.view))


async def check_updates(request: web.Request) -> web.Response:
    """Run a check now, then 200 with the new state."""
    service = _service(request)
    return web.json_response(await asyncio.to_thread(service.check))


async def apply_update(request: web.Request) -> web.StreamResponse:
    """Stream the update's log. 409 while one runs or when no clean update is waiting."""
    service = _service(request)
    return await _stream_job(request, service.apply_refusal, service.apply)


async def undo_update(request: web.Request) -> web.StreamResponse:
    """Stream the undo's log. 409 while an update runs or when there's nothing to undo."""
    service = _service(request)
    return await _stream_job(request, service.undo_refusal, service.undo)


async def get_prompt(request: web.Request) -> web.Response:
    """200 `{prompt}`: the Hand to Claude merge request."""
    service = _service(request)
    return web.json_response({"prompt": await asyncio.to_thread(service.prompt)})


async def _stream_job(
    request: web.Request,
    refusal: Callable[[], str | None],
    job: Callable[[Callable[[str], None]], bool],
) -> web.StreamResponse:
    reason = await asyncio.to_thread(refusal)
    if reason is not None:
        raise web.HTTPConflict(text=json.dumps({"error": reason}), content_type="application/json")
    response, send = await open_ndjson(request)
    try:
        code = 0 if await _run_streaming(job, send) else 1
    except UpdateBusy as error:  # lost a race since the refusal check
        await _send_quietly(send, {"line": str(error), "busy": True})
        code = 1
    except Exception:
        log.exception("an update job broke unexpectedly")
        await _send_quietly(send, {"line": UNEXPECTED_WORDS})
        code = 1
    await close_ndjson(response, send, code)
    # Only now, with `{"exit"}` written and the reply ended, may the server restart.
    try:
        request.app[SERVICES_KEY].updates.stream_ended()
    except OSError as error:
        log.error("The console wasn't restarted and still runs the old version: %s", error)
    return response


async def _run_streaming(job: Callable[[Callable[[str], None]], bool], send: Send) -> bool:
    """Run the blocking `job` in a thread, sending each line it logs as it comes."""
    loop = asyncio.get_running_loop()
    lines: asyncio.Queue[str | None] = asyncio.Queue()

    def log_line(line: str) -> None:
        loop.call_soon_threadsafe(lines.put_nowait, line)

    finished = asyncio.ensure_future(asyncio.to_thread(job, log_line))
    # Queued after every line the job logged, since both go through the loop in order.
    finished.add_done_callback(lambda _: lines.put_nowait(None))
    while (line := await lines.get()) is not None:
        await _send_quietly(send, {"line": line})
    return finished.result()


async def _send_quietly(send: Send, record: dict) -> None:
    # A closed page only means nobody reads the rest; the job runs to the end.
    with contextlib.suppress(ConnectionError, RuntimeError):
        await send(record)


# The update button changes the checkout and restarts the server: PC only.
ROUTES = (
    RouteSpec("GET", "/api/updates", get_updates, LOCAL),
    RouteSpec("POST", "/api/updates/check", check_updates, LOCAL),
    RouteSpec("POST", "/api/updates/apply", apply_update, LOCAL),
    RouteSpec("POST", "/api/updates/undo", undo_update, LOCAL),
    RouteSpec("GET", "/api/updates/prompt", get_prompt, LOCAL),
)

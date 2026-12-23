"""POST /api/scheduler/commands {commands} (door: local): replace the allowed commands.

The scheduler asks on the desktop and saves only on Allow, waiting up to 120 s. Its answer
is the same words for Deny and for no answer, so the route adds `timed_out` (a refusal that
took the whole 120 s). One dialog at a time: a second POST while one is up is a 409. A
refusal still answers 200 with the CLI's JSON; a `setup` activity row is written either way.
"""

import asyncio
import time

from aiohttp import web

from signal_console.server.routes.json_body import read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.scheduler.common import (
    PATH,
    cli_json,
    field,
    is_ok,
    scheduler_context,
)
from signal_console.server.routes.tool_pages.common import json_error
from signal_console.server.tool_pages.schedule import (
    DIALOG_CALL_TIMEOUT_S,
    MAX_COMMANDS_JSON_CHARS,
    PROVIDER,
    check_json_size,
    scheduler_write,
)

DIALOG_ANSWER_S = 120.0
BUSY_WORDS = "the desktop dialog is already up; answer it first"
_DIALOG_LOCK = asyncio.Lock()


def _first_error(reply: dict) -> str:
    errors = reply.get("errors")
    if isinstance(errors, dict) and errors:
        return str(next(iter(errors.values())))
    return str(reply.get("error") or "no reason given")


async def post_commands(request: web.Request) -> web.Response:
    """`{commands}` -> the CLI's JSON plus `timed_out`."""
    body = await read_json_object(request)
    commands = field(
        lambda v: check_json_size(v, MAX_COMMANDS_JSON_CHARS, "commands"), body.get("commands")
    )
    if _DIALOG_LOCK.locked():
        raise json_error(web.HTTPConflict, BUSY_WORDS)
    async with _DIALOG_LOCK:
        started = time.monotonic()
        reply = await cli_json(
            scheduler_write(("commands", "set"), commands, DIALOG_CALL_TIMEOUT_S)
        )
        waited = time.monotonic() - started
    ctx = scheduler_context(request)
    if is_ok(reply):
        PROVIDER.invalidate_commands()
        ctx.activity.record("setup", f"allowed commands approved ({len(commands)})")
    else:
        ctx.activity.record("setup", f"allowed commands not changed: {_first_error(reply)}")
    timed_out = not is_ok(reply) and waited >= DIALOG_ANSWER_S
    return web.json_response({**reply, "timed_out": timed_out})


ROUTES = (RouteSpec("POST", f"{PATH}/commands", post_commands, LOCAL),)

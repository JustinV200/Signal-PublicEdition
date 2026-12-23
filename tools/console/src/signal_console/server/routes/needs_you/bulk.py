"""The bulk Needs you routes (door: local): Done and Snooze for several waits, and Undo.

- `POST /api/needs-you/done {refs}` -> `{op, changed: [ref], skipped: [ref]}`: closes the
  waits as resolved under one op. It tells no agent.
- `POST /api/needs-you/snooze {refs, preset}` -> `{op, until, changed, skipped}`: `preset` is
  hour, morning or week (`signal_console.needs_you.snooze_until`).
- `POST /api/needs-you/undo {op}` -> `{changed: [ref]}`: reopens what that op closed or snoozed.

A bad body or preset, or an op the library refuses, is a 400 `{error}`; an unreadable or
unwritable brief a 502. Each writes one activity row naming refs and ids only.
"""

import asyncio

from aiohttp import web
from signal_brief import OpResult, close_entries, revert_op, snooze_entries

from signal_console.needs_you import snooze_until
from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.needs_you.checks import (
    PATH,
    brief_context,
    checked_op,
    checked_refs,
    guarded,
    now_local,
)
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY


def _refs(result: OpResult) -> list[str]:
    return [entry.ref for entry in result.changed]


async def post_done(request: web.Request) -> web.Response:
    """`{refs}` -> `{op, changed, skipped}`."""
    refs = checked_refs((await read_json_object(request)).get("refs"), waits_only=True)
    paths = request.app[SERVICES_KEY].brief_paths
    result = await guarded(
        lambda: asyncio.to_thread(close_entries, paths, refs, "resolved", now_local()), "written"
    )
    brief_context(request).activity.record("closed", f"closed {', '.join(_refs(result)) or 'none'}")
    return web.json_response(
        {"op": result.op, "changed": _refs(result), "skipped": list(result.skipped)}
    )


async def post_snooze(request: web.Request) -> web.Response:
    """`{refs, preset}` -> `{op, until, changed, skipped}`."""
    body = await read_json_object(request)
    refs = checked_refs(body.get("refs"))
    now = now_local()
    try:
        until = snooze_until(str(body.get("preset")), now)
    except ValueError as error:
        raise bad_request(str(error)) from error
    paths = request.app[SERVICES_KEY].brief_paths
    result = await guarded(
        lambda: asyncio.to_thread(snooze_entries, paths, refs, until, now), "written"
    )
    clock = until.strftime("%a %H:%M")
    brief_context(request).activity.record(
        "snoozed", f"snoozed {', '.join(_refs(result)) or 'none'} until {clock}"
    )
    return web.json_response(
        {
            "op": result.op,
            "until": until.isoformat(timespec="seconds"),
            "changed": _refs(result),
            "skipped": list(result.skipped),
        }
    )


async def post_undo(request: web.Request) -> web.Response:
    """`{op}` -> `{changed}`."""
    op = checked_op((await read_json_object(request)).get("op"))
    paths = request.app[SERVICES_KEY].brief_paths
    result = await guarded(lambda: asyncio.to_thread(revert_op, paths, op, now_local()), "written")
    brief_context(request).activity.record("reopened", f"reopened {op}")
    return web.json_response({"changed": _refs(result)})


ROUTES = (
    RouteSpec("POST", f"{PATH}/done", post_done, LOCAL),
    RouteSpec("POST", f"{PATH}/snooze", post_snooze, LOCAL),
    RouteSpec("POST", f"{PATH}/undo", post_undo, LOCAL),
)

"""The page's reads: GET /api/tools/<tool>/page and POST /api/tools/<tool>/check (door: local).

GET answers the asked `parts` (status, settings, activity, view, advanced; default all),
each `{ok, data}` or `{ok: false, error, fix?, command?}`, read at the same time, so one
failing never fails the rest. `before` pages the activity back. Check again forces a fresh
status read and writes a `setup` row for the words it found.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from aiohttp import web

from signal_console.server.routes.json_body import bad_request
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import (
    TOOL_PART,
    activity_log,
    context_for,
    tool_of,
)
from signal_console.server.services import SERVICES_KEY
from signal_console.server.tool_pages import (
    Provider,
    ProviderContext,
    read_part,
    read_settings,
    read_status,
    shown_words,
)

PART_NAMES = ("status", "settings", "activity", "view", "advanced")
MAX_BEFORE_CHARS = 40
COULDNT_READ_SETUP = "Check again: couldn't read setup"


def _asked_parts(query: str | None) -> list[str]:
    """The parts a `parts=a,b` query names, in the page's order; all of them when absent.

    Raises:
        web.HTTPBadRequest: A name isn't one of PART_NAMES.
    """
    if query is None:
        return list(PART_NAMES)
    names = [name for name in query.split(",") if name]
    unknown = [name for name in names if name not in PART_NAMES]
    if unknown or not names:
        raise bad_request(f"parts must be a comma list of {', '.join(PART_NAMES)}")
    return [name for name in PART_NAMES if name in names]


def _before(request: web.Request) -> str | None:
    """The `before` query (an ISO time), or None.

    Raises:
        web.HTTPBadRequest: It is longer than MAX_BEFORE_CHARS.
    """
    before = request.query.get("before")
    if before is not None and len(before) > MAX_BEFORE_CHARS:
        raise bad_request(f"before must be at most {MAX_BEFORE_CHARS} characters")
    return before


def _readers(
    request: web.Request, tool: str, provider: Provider, ctx: ProviderContext
) -> dict[str, Callable[[], Awaitable[Any]]]:
    """How to read each part for this tool."""
    runner = request.app[SERVICES_KEY].setup
    before = _before(request)

    async def activity() -> dict[str, Any]:
        rows, more = activity_log(request).read(tool, before)
        return {"rows": rows, "more": more}

    return {
        "status": lambda: read_status(runner, tool, ctx.repo_root),
        "settings": lambda: read_settings(runner, tool),
        "activity": activity,
        "view": lambda: provider.view(ctx),
        "advanced": lambda: provider.advanced(ctx),
    }


async def get_page(request: web.Request) -> web.Response:
    """`?parts=a,b&before=<iso>` -> `{tool, <part>: {ok, data | error...}, ...}`."""
    tool, provider = tool_of(request)
    parts = _asked_parts(request.query.get("parts"))
    readers = _readers(request, tool, provider, context_for(request, tool))
    results = await asyncio.gather(*(read_part(readers[name]) for name in parts))
    return web.json_response({"tool": tool, **dict(zip(parts, results, strict=True))})


async def check_again(request: web.Request) -> web.Response:
    """Read the status fresh -> the `status` part; always 200 (a failure is in the part)."""
    tool, _ = tool_of(request)
    ctx = context_for(request, tool)
    runner = request.app[SERVICES_KEY].setup
    part = await read_part(lambda: read_status(runner, tool, ctx.repo_root, force=True))
    row = part["data"]["row"] if part["ok"] else None
    ctx.activity.record("setup", f"Check again: {shown_words(row)}" if row else COULDNT_READ_SETUP)
    return web.json_response(part)


ROUTES = (
    RouteSpec("GET", f"/api/tools/{TOOL_PART}/page", get_page, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL_PART}/check", check_again, LOCAL),
)

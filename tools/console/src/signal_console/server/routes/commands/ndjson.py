"""A streamed NDJSON reply: `{"line": ...}` records as a command runs, then `{"exit": code}`.

Shared by the setup wizard's /api/setup/run and the update routes, so the page reads
both the same way.
"""

import contextlib
import json
from collections.abc import Awaitable, Callable
from typing import Any

from aiohttp import web

NDJSON = "application/x-ndjson"
Send = Callable[[dict[str, Any]], Awaitable[None]]


async def open_ndjson(request: web.Request) -> tuple[web.StreamResponse, Send]:
    """Start a 200 NDJSON reply. Returns it and a function that writes one record."""
    response = web.StreamResponse(headers={"Content-Type": NDJSON, "Cache-Control": "no-store"})
    await response.prepare(request)

    async def send(record: dict[str, Any]) -> None:
        await response.write((json.dumps(record) + "\n").encode("utf-8"))

    return response, send


async def close_ndjson(response: web.StreamResponse, send: Send, code: int) -> None:
    """Write the `{"exit": code}` record and end the reply."""
    # The page may have gone away; the command already finished and saved its progress.
    with contextlib.suppress(ConnectionError, RuntimeError):
        await send({"exit": code})
        await response.write_eof()


# A helper: it serves no route. (registry.py)
ROUTES = ()

"""What the scheduler routes share: the tool, the context, id checks and CLI errors.

Not a route module (`ROUTES = ()`). Every scheduler route is local-door only (D18).
"""

from collections.abc import Awaitable, Callable
from typing import Any

from aiohttp import web

from signal_console.server.routes.json_body import bad_request
from signal_console.server.routes.tool_pages.common import context_for, json_error
from signal_console.server.tool_pages import ProviderContext, ToolReadError

TOOL = "scheduler"
PATH = "/api/scheduler"

ROUTES = ()


def scheduler_context(request: web.Request) -> ProviderContext:
    """What the scheduler provider may use for this request."""
    return context_for(request, TOOL)


def field(check: Callable[[Any], Any], value: Any) -> Any:
    """`check(value)`, or a 400 with its words."""
    try:
        return check(value)
    except ValueError as error:
        raise bad_request(str(error)) from error


async def cli_json(call: Awaitable[dict]) -> dict:
    """The scheduler CLI's JSON reply, or a 502 with the words of why there is none."""
    try:
        return await call
    except ToolReadError as error:
        raise json_error(web.HTTPBadGateway, error.words) from error


def is_ok(reply: dict) -> bool:
    """Whether the CLI said `ok: true` (the page's activity rows are written only then)."""
    return reply.get("ok") is True

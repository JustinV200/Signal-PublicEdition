"""What the Needs you routes share: body checks, the activity row, the 502 for a bad brief.

Not a route module (`ROUTES = ()`).
"""

import re
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from aiohttp import web
from signal_brief import MAX_LONG_ANSWER_CHARS, OP_PATTERN, BriefLogError

from signal_console.server.routes.json_body import bad_request
from signal_console.server.routes.tool_pages.common import context_for, json_error
from signal_console.server.tool_pages import ProviderContext

ROUTES = ()

PATH = "/api/needs-you"
TOOL = "brief"
REF_PATTERN = re.compile(r"^[A-Z][0-9]{1,9}$")
WAIT_REF_PATTERN = re.compile(r"^W[0-9]{1,9}$")
MAX_REFS = 50
# The library's own cap on an answer (its longest kind); checked here so a huge body is a plain 400.
MAX_VALUE_CHARS = MAX_LONG_ANSWER_CHARS


def now_local() -> datetime:
    """The current local time, aware."""
    return datetime.now().astimezone()


def checked_ref(value: Any) -> str:
    """A wait ref like W12, else 400."""
    if not isinstance(value, str) or not REF_PATTERN.fullmatch(value):
        raise bad_request("ref must be a ref like W12")
    return value


def checked_refs(value: Any, waits_only: bool = False) -> list[str]:
    """A list of 1 to MAX_REFS different refs (only W refs if `waits_only`), else 400."""
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_REFS:
        raise bad_request(f"refs must be a list of 1 to {MAX_REFS} refs")
    refs = [checked_ref(item) for item in value]
    if waits_only and not all(WAIT_REF_PATTERN.fullmatch(ref) for ref in refs):
        raise bad_request("refs must be wait refs like W12")
    if len(set(refs)) != len(refs):
        raise bad_request("refs must differ")
    return refs


def checked_value(value: Any) -> str:
    """The answer text, else 400 (the library checks it fits the ask)."""
    if not isinstance(value, str) or len(value) > MAX_VALUE_CHARS:
        raise bad_request(f"value must be text of at most {MAX_VALUE_CHARS} characters")
    return value


def checked_op(value: Any) -> str:
    """An op id like op-1a2b3c4d, else 400."""
    if not isinstance(value, str) or not OP_PATTERN.fullmatch(value):
        raise bad_request("op must be an op id")
    return value


def brief_context(request: web.Request) -> ProviderContext:
    """The brief tool's context: where activity rows go."""
    return context_for(request, TOOL)


async def guarded(call: Callable[[], Awaitable[Any]], verb: str = "read") -> Any:
    """Await `call()`; a bad brief state is a 502, a library ValueError a 400 with its words."""
    try:
        return await call()
    except ValueError as error:
        raise bad_request(str(error)) from error
    except BriefLogError as error:
        raise json_error(web.HTTPBadGateway, f"the brief's state couldn't be {verb}") from error

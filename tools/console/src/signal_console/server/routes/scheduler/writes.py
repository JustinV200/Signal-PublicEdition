"""The scheduler page's item writes (door: local): save, pause, resume, delete, run, test-run.

Each runs the scheduler's CLI with the write token and `--creator page`. The CLI's JSON
answer, ok or not, is returned unchanged (200); no CLI answer is a 502. An activity row is
written only when the CLI said `ok`. Owner is the server's: add and test force "owner", edit
drops it (see `tool_pages.schedule._writes`). Activity rows name the item, never its id: a
by-id write sends the row's words as `label`.
"""

from typing import Any

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.scheduler.common import (
    PATH,
    TOOL,
    cli_json,
    field,
    is_ok,
    scheduler_context,
)
from signal_console.server.schedule_events import schedules_changed
from signal_console.server.services import SERVICES_KEY
from signal_console.server.tool_pages.frame import clean_text
from signal_console.server.tool_pages.schedule import (
    MAX_ITEM_JSON_CHARS,
    MAX_SUMMARY_CHARS,
    check_item_id,
    check_json_size,
    item_label,
    page_item,
    scheduler_write,
)

SAVED_FALLBACK = "saved from this page"
TEST_RUN_WORDS = "queued; the daemon runs it through its guards"
UNNAMED_WORDS = "a schedule with no name"


def _item(body: dict[str, Any]) -> dict:
    return field(lambda v: check_json_size(v, MAX_ITEM_JSON_CHARS, "item"), body.get("item"))


def _summary(body: dict[str, Any]) -> str:
    summary = body.get("summary", "")
    if not isinstance(summary, str) or len(summary) > MAX_SUMMARY_CHARS:
        raise bad_request(f"summary must be text of at most {MAX_SUMMARY_CHARS} characters")
    return clean_text(summary, MAX_SUMMARY_CHARS) or SAVED_FALLBACK


def _label(body: dict[str, Any]) -> str:
    """The row's words the page sent for the activity row (a fallback when the item has no name)."""
    label = body.get("label", "")
    if not isinstance(label, str) or len(label) > MAX_SUMMARY_CHARS:
        raise bad_request(f"label must be text of at most {MAX_SUMMARY_CHARS} characters")
    return clean_text(label, MAX_SUMMARY_CHARS) or UNNAMED_WORDS


def _saved_words(reply: dict[str, Any], summary: str) -> str:
    """`<name>: <summary>` for a named item; just the summary for an unnamed one (never its id)."""
    item = reply.get("item")
    name = item.get("name") if isinstance(item, dict) else None
    return f"{name}: {summary}" if isinstance(name, str) and name else summary


async def post_save(request: web.Request) -> web.Response:
    """`{id?, item, summary?}` -> the CLI's `{ok, item}`; no `id` adds, an `id` edits."""
    body = await read_json_object(request)
    item_id = body.get("id")
    if item_id is not None:
        field(check_item_id, item_id)
    item, summary = _item(body), _summary(body)
    is_edit = item_id is not None
    args = ("edit", item_id) if is_edit else ("add",)
    reply = await cli_json(scheduler_write(args, page_item(item, is_edit=is_edit)))
    if is_ok(reply):
        scheduler_context(request).activity.record("saved", _saved_words(reply, summary))
        schedules_changed(request.app[SERVICES_KEY], TOOL)
    return web.json_response(reply)


def _by_id(verb: str, kind: str):
    """A handler that runs `scheduler <verb> <id>` and records `kind` with the item's label."""

    async def handler(request: web.Request) -> web.Response:
        body = await read_json_object(request)
        item_id, label = field(check_item_id, body.get("id")), _label(body)
        reply = await cli_json(scheduler_write((verb, item_id)))
        if is_ok(reply):
            scheduler_context(request).activity.record(kind, item_label(reply, label))
            schedules_changed(request.app[SERVICES_KEY], TOOL)
        return web.json_response(reply)

    handler.__name__ = f"post_{verb}"
    return handler


async def post_run(request: web.Request) -> web.Response:
    """`{id, label?}` -> the CLI's `{ok, request}`: a run queued for the daemon."""
    body = await read_json_object(request)
    item_id, label = field(check_item_id, body.get("id")), _label(body)
    reply = await cli_json(scheduler_write(("run", item_id)))
    if is_ok(reply):
        scheduler_context(request).activity.record("run now", f"{label} queued")
    return web.json_response(reply)


async def post_test_run(request: web.Request) -> web.Response:
    """`{item}` -> the CLI's `{ok, request}`: an unsaved item queued as a test run."""
    item = _item(await read_json_object(request))
    reply = await cli_json(
        scheduler_write(("run", "--item-json", "-"), page_item(item, is_edit=False))
    )
    if is_ok(reply):
        scheduler_context(request).activity.record("test run", TEST_RUN_WORDS)
    return web.json_response(reply)


ROUTES = (
    RouteSpec("POST", f"{PATH}/save", post_save, LOCAL),
    RouteSpec("POST", f"{PATH}/pause", _by_id("pause", "paused"), LOCAL),
    RouteSpec("POST", f"{PATH}/resume", _by_id("resume", "resumed"), LOCAL),
    RouteSpec("POST", f"{PATH}/delete", _by_id("delete", "deleted"), LOCAL),
    RouteSpec("POST", f"{PATH}/run", post_run, LOCAL),
    RouteSpec("POST", f"{PATH}/test-run", post_test_run, LOCAL),
)

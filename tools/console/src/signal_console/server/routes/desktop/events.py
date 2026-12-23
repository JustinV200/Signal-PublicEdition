"""GET /api/desktop/events (door: local): the event stream a desktop shell shows.

The page's stream (routes/stream.py), cut down to what a bar, panel or notification needs:
no board, voice, room or setup events, and no error texts. Its shapes are in README.md.
An open one counts as a viewer like any page's, so Signal's own Allow and question dialogs
stay closed while the shell is connected and come back when it goes.
"""

import asyncio
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

from aiohttp import web

from signal_console.paths import DESKTOP_KEY_HEADER
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.stream import stream_events
from signal_console.server.services import SERVICES_KEY
from signal_console.server.task_marks import is_held_back

# When the daemon gives up on a request: its approval timeout, and question_timeout_s.
# agents/bridge/live_view.py hard-codes the same two plus a margin; change them together.
APPROVAL_WAIT = timedelta(seconds=120)
QUESTION_WAIT = timedelta(seconds=900)
# The key is checked when the stream opens, so an open one looks again this often.
KEY_CHECK_S = 5.0
# What a shell compares with the version it was written for. Goes up when an older shell would no
# longer work, not when something is only added.
DOOR_VERSION = 1
PASSED = frozenset(
    {"daemon", "full_auto", "approval_resolved", "question_resolved", "message", "delivery"}
)


def desktop_event(name: str, data: dict[str, Any]) -> dict[str, Any] | None:
    """What a shell gets for one event, or None for one it doesn't."""
    if name in PASSED:
        return data
    if name == "state":
        return {"away": data.get("away"), "version": DOOR_VERSION}
    if name == "tree":
        return {"agents": [_agent(node) for node in _nodes(data.get("tree"))]}
    if name == "approval":
        return data | {"expiresAt": _after(data.get("at"), APPROVAL_WAIT)}
    if name == "question":
        return data | {"expiresAt": _after(data.get("at"), QUESTION_WAIT)}
    return None


async def events(request: web.Request) -> web.StreamResponse:
    """Stream the shell's events until it goes away, the key goes or the server stops."""
    task = asyncio.current_task()
    assert task is not None  # aiohttp runs every handler in a task
    watch = asyncio.create_task(_cancel_without_key(request, task))
    try:
        return await stream_events(request, desktop_event)
    finally:
        watch.cancel()


async def _cancel_without_key(request: web.Request, stream: asyncio.Task[Any]) -> None:
    key = request.app[SERVICES_KEY].desktop_key
    while key.matches(request.headers.get(DESKTOP_KEY_HEADER, "")):
        await asyncio.sleep(KEY_CHECK_S)
    stream.cancel()


def _nodes(tree: Any) -> Iterator[dict[str, Any]]:
    """Every agent in the tree, main first."""
    if not isinstance(tree, dict):
        return
    managers = tree.get("managers")
    for node in (tree.get("main"), *(managers if isinstance(managers, list) else ())):
        if isinstance(node, dict):
            yield node


def _agent(node: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": node.get("id"),
        "role": node.get("role"),
        "name": node.get("name"),
        # A private job (tools/sessions): a shell must not pass its text on.
        "isPrivate": node.get("is_private") is True,
        # Missing counts as room text. A shell must not show such a name as Signal's own.
        "nameIsRoomText": node.get("name_is_room_text") is not False,
        # Same reading as the page's mayHoldRoomText (task_marks.is_held_back): a missing or odd
        # mark counts as holding room text.
        "hasRoomText": is_held_back(node),
        "state": node.get("state"),
        "task": node.get("current_task"),
        "error": bool(node.get("error")),
        "needsYou": node.get("needs_owner_at") is not None,
        "updatedAt": node.get("updated_at"),
    }


def _after(moment: Any, wait: timedelta) -> str | None:
    """An event's ISO time plus `wait`, or None without a readable time."""
    try:
        return (datetime.fromisoformat(moment) + wait).isoformat(timespec="milliseconds")
    except (TypeError, ValueError):
        return None


ROUTES = (RouteSpec("GET", "/api/desktop/events", events, LOCAL),)

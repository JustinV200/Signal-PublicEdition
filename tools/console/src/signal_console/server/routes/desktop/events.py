"""GET /api/desktop/events (door: local): the event stream a desktop shell shows.

The page's stream (routes/stream.py), cut down to what a bar, panel or notification needs:
no board, voice, room or setup events, and no error texts. Its shapes are in README.md.
An open one counts as a viewer like any page's, so Signal's own Allow and question dialogs
stay closed while the shell is connected and come back when it goes. With `?agent=<id>` it
sends only that agent's events, and doesn't count as a viewer: it can't show the others' approvals.
"""

import asyncio
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

from aiohttp import web

from signal_console.agents.bridge import without_model_path
from signal_console.paths import DESKTOP_KEY_HEADER
from signal_console.server.routes.agents.ids import checked_agent_id
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.stream import ShapeEvent, stream_events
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
    # Only named managers have these (agents/bridge/named_events.py).
    | {"tool", "turn_end"}
)
# What `?agent=` still gets that isn't about one agent (its tree is cut to that agent).
NOT_ABOUT_ONE_AGENT = frozenset({"state", "daemon", "full_auto"})


def desktop_event(name: str, data: dict[str, Any]) -> dict[str, Any] | None:
    """What a shell gets for one event, or None for one it doesn't."""
    if name in PASSED:
        return data
    if name == "delta":
        # Only a named manager's, and without the mark that says so.
        if data.get("isNamed") is not True:
            return None
        return {key: value for key, value in data.items() if key != "isNamed"}
    if name == "state":
        return {"away": data.get("away"), "version": DOOR_VERSION}
    if name == "tree":
        return {"agents": [_agent(node) for node in _nodes(data.get("tree"))]}
    if name == "approval":
        return data | {"expiresAt": _after(data.get("at"), APPROVAL_WAIT)}
    if name == "question":
        return data | {"expiresAt": _after(data.get("at"), QUESTION_WAIT)}
    return None


def events_of(agent: str) -> ShapeEvent:
    """`desktop_event` for a stream that shows only the agent with this id."""

    def shape(name: str, data: dict[str, Any]) -> dict[str, Any] | None:
        is_shown = name == "tree" or name in NOT_ABOUT_ONE_AGENT or data.get("agent") == agent
        shown = desktop_event(name, data) if is_shown else None
        if name == "tree" and shown is not None:
            return {"agents": [node for node in shown["agents"] if node["id"] == agent]}
        return shown

    return shape


async def events(request: web.Request) -> web.StreamResponse:
    """Stream the shell's events until it goes away, the key goes or the server stops.

    `?agent=<id>`: only that agent's, not counted as a viewer; a malformed id is a 400.
    """
    is_whole = "agent" not in request.query
    shape = desktop_event if is_whole else events_of(checked_agent_id(request.query["agent"]))
    task = asyncio.current_task()
    assert task is not None  # aiohttp runs every handler in a task
    watch = asyncio.create_task(_cancel_without_key(request, task))
    try:
        return await stream_events(request, shape, is_viewer=is_whole)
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
        "manager": _manager(node),
    }


def _manager(node: dict[str, Any]) -> dict[str, Any] | None:
    """A named manager's name, model and switch under way; None for every other agent."""
    if not isinstance(node.get("named"), str):
        return None
    label = without_model_path(node.get("model_label"))
    return {
        "name": node.get("name"),
        "model": {"label": label, "isLocal": node.get("source") == "local"},
        "switching": _switching(node.get("model_switch")),
    }


def _switching(switch: Any) -> dict[str, Any] | None:
    if not isinstance(switch, dict):
        return None
    to_label, text = switch.get("to_label"), switch.get("text")
    shown = without_model_path(to_label)
    if isinstance(text, str) and isinstance(to_label, str):
        text = text.replace(to_label, shown)  # The line names the model too.
    return {"toLabel": shown, "state": switch.get("state"), "text": text}


def _after(moment: Any, wait: timedelta) -> str | None:
    """An event's ISO time plus `wait`, or None without a readable time."""
    try:
        return (datetime.fromisoformat(moment) + wait).isoformat(timespec="milliseconds")
    except (TypeError, ValueError):
        return None


ROUTES = (RouteSpec("GET", "/api/desktop/events", events, LOCAL),)

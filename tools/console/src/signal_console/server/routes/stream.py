"""GET /api/events: the Server-Sent Events feed (state, tasks, chat, deliveries, notes, agents).

Needs the X-Console-Token header like every page route, so the page reads it
with a streaming fetch() (EventSource can't send headers). The body is plain
text/event-stream: `event: <name>`, `data: <one-line JSON>`, a blank line, and
`: keepalive` comment lines while idle.

On connect it sends the current state and tasks, then replays the kept history
(message, delivery, voice and note events), then the agents' live view (the
tree, the daemon's up/down, full auto, throttled mode, replies mid-stream and waiting approvals;
agents/bridge), then streams live events. It subscribes before the replay, so nothing falls in the
gap, but an event may arrive twice. The agent events' shapes are in
agents/bridge/README.md; an open stream counts as a viewer (plan D8).

Dedupe rule: every event except `state`, `tasks`, `tree`, `full_auto`, `throttled_mode` and
`daemon` has an `id` that is unique across all event types and the same on every replay, so a
client keeps the first event it sees with a given id and drops repeats. Those
six have no id; each one is a full snapshot that replaces the last. A
`delivery` names its message in `messageId`. Its status is `sent`, `queued` or
`failed` for a typed message (a queued one the daemon drops later gets a second
delivery, `failed`), and `running`, then `done` (with `result`) or `failed`
(with `error`), for a button.
"""

import asyncio
import json
from collections.abc import Callable
from typing import Any

from aiohttp import web

from signal_console.server.events import END_OF_STREAM
from signal_console.server.routes.registry import REMOTE, RouteSpec
from signal_console.server.services import SERVICES_KEY

# A comment line this often keeps idle connections open and finds dead ones. The page
# reopens a stream that sends nothing for 20 s (web/src/api/events.ts STALL_MS), so this
# must stay well under that.
KEEPALIVE_S = 5.0


# Turns each event (name, data) into the data this stream may show (the phone door trims it),
# or None for an event it doesn't send.
ShapeEvent = Callable[[str, dict[str, Any]], dict[str, Any] | None]


async def events(request: web.Request) -> web.StreamResponse:
    """Stream the console's events until the page goes away or the server stops."""
    return await stream_events(request, _whole)


async def stream_events(
    request: web.Request, shape_event: ShapeEvent, *, is_viewer: bool = True
) -> web.StreamResponse:
    """Stream the events, passing every event's data through `shape_event` first.

    Args:
        request: The GET /api/events request (already admitted by the app's guard).
        shape_event: Returns the data this stream sends for (name, data), or None to skip the
            event; the local page sends all.
        is_viewer: Whether the open stream counts as a viewer (EventHub.subscribe).
    """
    services = request.app[SERVICES_KEY]
    response = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
    await response.prepare(request)
    queue = services.events.subscribe(is_viewer=is_viewer)
    try:
        await _send(response, "state", shape_event("state", await services.status.snapshot()))
        await _send(response, "tasks", shape_event("tasks", services.tasks.current()))
        for name, data in services.events.history() + services.bridge.view.replay():
            await _send(response, name, shape_event(name, data))
        await _stream(response, queue, shape_event)
    except ConnectionResetError:
        pass  # The page closed the stream; nothing to clean up beyond unsubscribing.
    finally:
        services.events.unsubscribe(queue)
    return response


async def _stream(
    response: web.StreamResponse, queue: asyncio.Queue[Any], shape_event: ShapeEvent
) -> None:
    while True:
        try:
            event = await asyncio.wait_for(queue.get(), KEEPALIVE_S)
        except TimeoutError:
            await response.write(b": keepalive\n\n")
            continue
        if event == END_OF_STREAM:
            return
        name, data = event
        await _send(response, name, shape_event(name, data))


def _whole(name: str, data: dict[str, Any]) -> dict[str, Any]:
    return data


async def _send(response: web.StreamResponse, name: str, data: dict[str, Any] | None) -> None:
    if data is None:
        # A comment in its place: a run of skipped events must not leave the stream silent
        # long enough for the page to think it stalled.
        await response.write(b": keepalive\n\n")
        return
    # json.dumps never emits a raw newline, so the data stays on one SSE line.
    await response.write(f"event: {name}\ndata: {json.dumps(data)}\n\n".encode())


# The phone door has its own handler (the trimmed stream, at most 3 open).
ROUTES = (RouteSpec("GET", "/api/events", events, REMOTE),)

"""The phone door's own route handlers, where it differs from the local page's.

The guard (guard.py) has already checked Host, identity, Origin, the page
session where one is needed, and the lockout. What differs from the local routes:
- login and pairing count bad keys toward the lockout, and a refusal names no local path;
- the state snapshot drops `openCommand` (a local path), the model strip and the PC's look;
- at most MAX_PHONE_STREAMS event streams are open at once, and only the room events of
  rooms.py are sent, trimmed (rooms.py also has the rooms routes' handlers);
- a send (to main or, through /api/agent/send, to any agent) is marked
  `[Signal console, phone]`, and the two share a cap of 20 a minute;
- only voice.start and voice.stop run as actions;
- a paired phones' file that can't be read is a 503 (door_trouble), never a 401,
  since the app forgets its device token on a 401.
"""

import asyncio
import logging
from typing import Any

from aiohttp import web

from signal_console.agents import PHONE_VIA
from signal_console.phone import DevicesFileError
from signal_console.server.remote.access import MAX_PHONE_STREAMS, PHONE_KEY
from signal_console.server.remote.guard import (
    DEVICE_TOKEN_HEADER,
    DEVICES_UNREADABLE,
    HTTP_TOO_MANY,
    NOT_SIGNED_IN,
    door_trouble,
    refuse,
)
from signal_console.server.remote.redact import redact_event
from signal_console.server.remote.rooms import PHONE_ROOM_EVENTS, trimmed
from signal_console.server.routes import (
    agent_send_request,
    read_json_object,
    run_action,
    stream_events,
)
from signal_console.server.security import SESSION_TOKEN_HEADER
from signal_console.server.services import SERVICES_KEY

# From server/routes/desktop/show.py.
SHOW_EVENT = "show"
# The only actions a phone may run; every board action is refused.
REMOTE_ACTIONS = frozenset({"voice.start", "voice.stop"})
# Named managers' tool calls and turn ends, for the PC (agents/bridge/named_events.py).
PC_ONLY_EVENTS = frozenset({"tool", "turn_end"})
# State keys a phone never sees: a local path, the model pickers' settings and the PC page's look.
HIDDEN_STATE_KEYS = frozenset({"openCommand", "models", "appearance"})
BAD_KEY = "that key is wrong, used or expired"
BAD_DEVICE = "this phone isn't paired (or was unpaired)"

log = logging.getLogger(__name__)


def remote_state(state: dict[str, Any]) -> dict[str, Any]:
    """The snapshot a phone may see: everything but HIDDEN_STATE_KEYS."""
    return {key: value for key, value in state.items() if key not in HIDDEN_STATE_KEYS}


def remote_event(name: str, data: dict[str, Any]) -> dict[str, Any] | None:
    """What the phone's stream sends for one event: the trimmed state, errors made generic,
    a room event trimmed as a room reply is, and None (nothing) for any other room event or a
    desktop shell's `show`, which is for the PC's windows.
    A private agent's events are never sent: its text stays on the PC. Nor are a named
    manager's tool calls and turn ends, or the mark on its deltas."""
    if name == SHOW_EVENT or name in PC_ONLY_EVENTS or data.get("private"):
        return None
    if name == "delta":
        return {key: value for key, value in data.items() if key != "isNamed"}
    if name.startswith("room."):
        return trimmed(data) if name in PHONE_ROOM_EVENTS else None
    return remote_state(data) if name == "state" else redact_event(name, data)


async def phone_login(request: web.Request) -> web.Response:
    """`{key}` (from the app's login key or `console phone link`) -> `{token}`, else 401."""
    phone = request.app[PHONE_KEY]
    key = (await read_json_object(request)).get("key")
    token = phone.sessions.log_in(key) if isinstance(key, str) else None
    if token is None:
        return _bad_key(request, BAD_KEY)
    return web.json_response({"token": token})


async def phone_pair(request: web.Request) -> web.Response:
    """`{key}` (a pairing key) -> `{token, label}`: the device token, shown this once."""
    phone = request.app[PHONE_KEY]
    key = (await read_json_object(request)).get("key")
    try:
        paired = phone.devices.pair(key) if isinstance(key, str) else None
    except DevicesFileError as error:
        return _devices_trouble(error)
    if paired is None:
        return _bad_key(request, BAD_KEY)
    token, device = paired
    phone.paired(device)
    log.info("phone door: paired %r", device.label)
    return web.json_response({"token": token, "label": device.label})


async def phone_login_key(request: web.Request) -> web.Response:
    """The device token in X-Console-Device -> `{key}`, a 60 s login key for the page."""
    phone = request.app[PHONE_KEY]
    try:
        used = phone.devices.use(request.headers.get(DEVICE_TOKEN_HEADER, ""))
    except DevicesFileError as error:
        return _devices_trouble(error)
    if used is None:
        return _bad_key(request, BAD_DEVICE)
    device, is_first_today = used
    phone.signed_in(device, is_first_today)
    return web.json_response({"key": phone.sessions.issue_login_key()})


async def phone_state(request: web.Request) -> web.Response:
    """The trimmed status snapshot."""
    return web.json_response(remote_state(await request.app[SERVICES_KEY].status.snapshot()))


async def phone_events(request: web.Request) -> web.StreamResponse:
    """The event stream with trimmed `state` events; 429 past MAX_PHONE_STREAMS open.

    The session check ran only when the stream opened, so the stream's task is
    kept on PhoneAccess (a revoke or `disable` cancels it at once) and is also
    cancelled when its session reaches PHONE_SESSION_MAX_AGE_S.
    """
    phone = request.app[PHONE_KEY]
    if len(phone.streams) >= MAX_PHONE_STREAMS:
        return refuse(HTTP_TOO_MANY, f"at most {MAX_PHONE_STREAMS} phone streams at once")
    seconds_left = phone.sessions.seconds_left(request.headers.get(SESSION_TOKEN_HEADER, ""))
    if seconds_left is None:  # the guard checked it; it aged out in between
        return refuse(401, NOT_SIGNED_IN)
    task = asyncio.current_task()
    assert task is not None  # aiohttp runs every handler in a task
    phone.streams.add(task)
    age_out = asyncio.get_running_loop().call_later(seconds_left, task.cancel)
    try:
        return await stream_events(request, remote_event)
    finally:
        age_out.cancel()
        phone.streams.discard(task)


async def phone_send(request: web.Request) -> web.Response:
    """/api/send and /api/agent/send: `{agent?, text, mode?}` -> 202 `{id}`, as the local route.

    Sent with the phone marker; 429 past 20 a minute (both paths share the cap).
    """
    console_request = agent_send_request(await read_json_object(request), PHONE_VIA)
    if not request.app[PHONE_KEY].sends.try_add():
        return refuse(HTTP_TOO_MANY, "too many messages from the phone; wait a minute")
    dispatcher = request.app[SERVICES_KEY].dispatcher
    return web.json_response({"id": dispatcher.submit(console_request)}, status=202)


async def phone_action(request: web.Request) -> web.Response:
    """`{action}`: voice.start or voice.stop only (403 for anything else), as the local route."""
    body = await read_json_object(request)
    name = body.get("action")
    # A non-string (a list, say) isn't hashable, so it's checked as a string first.
    if not (isinstance(name, str) and name in REMOTE_ACTIONS):
        return refuse(403, "only voice start and stop can run from the phone")
    return await run_action(request.app[SERVICES_KEY], body)


def _bad_key(request: web.Request, reason: str) -> web.Response:
    # Counted toward the lockout; the reason goes to server.log too.
    request.app[PHONE_KEY].lock.record_failure()
    log.warning("phone door: bad key on %s", request.path)
    return refuse(401, reason)


def _devices_trouble(error: DevicesFileError) -> web.Response:
    # Not counted toward the lockout: the phone's key or token may be fine.
    log.error("phone door: %s", error)
    return door_trouble(
        DEVICES_UNREADABLE, "the PC can't read its paired phones' file; try again soon"
    )

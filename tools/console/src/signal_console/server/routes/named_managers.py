"""Settings > Named managers: /api/named-managers (door: local), and what the desktop's share.

The list, saves, deletes and the restore work on the console's own file
(signal_console.named_managers); opening one is the sessions daemon's `open_named`. No agent
can call any of it: the daemon ops take no sender.
"""

import asyncio
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from aiohttp import web
from signal_jsonstate import StateFileError

from signal_console.agents import DaemonError, DaemonRefused
from signal_console.named_managers import (
    MAX_NAME_CHARS,
    ManagerError,
    ManagerRefused,
    delete_manager,
    has_last_good,
    read_managers,
    restore_last_good,
    save_manager,
)
from signal_console.paths import NAMED_MANAGERS_FILE, NAMED_MANAGERS_LOCK_FILE
from signal_console.server.routes.json_body import (
    bad_request,
    daemon_gateway,
    is_unknown_op,
    read_json_object,
)
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY

# The page says in front of it what failed; the desktop door never shows it.
IN_USE = "The file is in use. Try again."

log = logging.getLogger(__name__)


async def read_body(request: web.Request, allowed: set[str]) -> dict[str, Any]:
    """The body as an object holding no other key than `allowed`, else 400."""
    body = await read_json_object(request)
    if not set(body) <= allowed:
        raise bad_request(f"the body takes only: {', '.join(sorted(allowed)) or 'nothing'}")
    return body


def checked_name(value: Any) -> str:
    """The value when it can be a manager's name, else 400."""
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_NAME_CHARS:
        raise bad_request("name must be a manager's name")
    return value


async def call_named(request: web.Request, op: str, args: dict[str, Any]) -> Any:
    """One of the daemon's named-manager ops.

    Raises:
        web.HTTPConflict: The daemon refused; `{error, code}`, the code with hyphens.
        web.HTTPBadGateway: It is unreachable, failed, or too old to know the op.
    """
    try:
        result = await request.app[SERVICES_KEY].daemon.call(op, args)
    except DaemonRefused as error:
        if is_unknown_op(error):
            raise daemon_gateway(error) from error
        raise _conflict(str(error), "refused") from error
    except DaemonError as error:
        raise daemon_gateway(error) from error
    # An expected refusal is a result with both keys (`named_models` has `refused` alone).
    if isinstance(result, dict) and result.get("refused") and "error" in result:
        raise _conflict(str(result["error"]), str(result["refused"]).replace("_", "-"))
    return result


async def get_managers(request: web.Request) -> web.Response:
    """`{managers, isUnreadable, hasLastGood}`; an unreadable file lists none."""
    path = _paths(request)[0]
    managers, is_unreadable = [], False
    try:
        managers = await asyncio.to_thread(read_managers, path)
    except ValueError:
        is_unreadable = True
    except OSError as error:
        log.warning("couldn't read the named managers: %s", error)
        raise _conflict(IN_USE, "refused") from error
    return web.json_response(
        {
            "managers": managers,
            "isUnreadable": is_unreadable,
            "hasLastGood": await asyncio.to_thread(has_last_good, path),
        }
    )


async def save(request: web.Request) -> web.Response:
    """`{id?, name, model, repo, instructions}` -> `{manager}`."""
    body = await read_json_object(request)
    path, lock = _paths(request)
    manager = await _change(lambda: save_manager(path, body, lock=lock))
    return web.json_response({"manager": manager})


async def delete(request: web.Request) -> web.Response:
    """`{id}` -> `{}`."""
    body = await read_body(request, {"id"})
    path, lock = _paths(request)
    await _change(lambda: delete_manager(path, body.get("id"), lock=lock))
    return web.json_response({})


async def restore(request: web.Request) -> web.Response:
    """`{}` -> `{restored}`: false when there was no last good copy and the list starts empty."""
    await read_body(request, set())
    path, lock = _paths(request)
    restored = await _change(lambda: restore_last_good(path, lock=lock))
    return web.json_response({"restored": restored})


async def open_manager(request: web.Request) -> web.Response:
    """`{name}` -> `{agent, name}`: finds its agent or makes it, starting no process."""
    body = await read_body(request, {"name"})
    result = await call_named(request, "open_named", {"name": checked_name(body.get("name"))})
    request.app[SERVICES_KEY].bridge.refresh_tree()
    return web.json_response({"agent": result["agent"], "name": result["name"]})


def _paths(request: web.Request) -> tuple[Path, Path]:
    """The settings file and its lock."""
    state_dir = request.app[SERVICES_KEY].state_dir
    return state_dir / NAMED_MANAGERS_FILE, state_dir / NAMED_MANAGERS_LOCK_FILE


async def _change[Result](write: Callable[[], Result]) -> Result:
    """Run one write in a thread (the lock may wait), turned into a 400 or 409."""
    try:
        return await asyncio.to_thread(write)
    except ManagerError as error:
        raise bad_request(str(error)) from error
    except ManagerRefused as error:
        raise _conflict(str(error), "refused") from error
    except StateFileError as error:
        log.warning("couldn't save the named managers: %s", error)
        raise _conflict(IN_USE, "refused") from error


def _conflict(words: str, code: str) -> web.HTTPConflict:
    return web.HTTPConflict(
        text=json.dumps({"error": words, "code": code}), content_type="application/json"
    )


ROUTES = (
    RouteSpec("GET", "/api/named-managers", get_managers, LOCAL),
    RouteSpec("POST", "/api/named-managers", save, LOCAL),
    RouteSpec("POST", "/api/named-managers/delete", delete, LOCAL),
    RouteSpec("POST", "/api/named-managers/restore", restore, LOCAL),
    RouteSpec("POST", "/api/named-managers/open", open_manager, LOCAL),
)

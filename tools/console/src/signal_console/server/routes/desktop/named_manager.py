"""/api/desktop/manager*: a desktop shell's named managers, found by name (door: local).

The calls and their shapes are in README.md. Each is one daemon op; a refusal is a 409
`{error, code}` (routes/named_managers.py), and a model named by its file shows only the
file's name (its `ref` stays whole, to send back).
"""

from typing import Any

from aiohttp import web

from signal_console.agents.bridge import without_model_path
from signal_console.server.routes.agents.model import checked_model
from signal_console.server.routes.json_body import bad_request
from signal_console.server.routes.named_managers import call_named, checked_name, read_body
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY

# The daemon's words for how a switch happens, in the door's camelCase.
HOW_NAMES = {"new_chat": "newChat"}


async def open_manager(request: web.Request) -> web.Response:
    """`{name}` -> `{agent, name, state, model: {label, isLocal}}`; finds it, or makes it."""
    name = checked_name((await read_body(request, {"name"})).get("name"))
    found = await call_named(request, "open_named", {"name": name})
    _refresh(request)
    model = {
        "label": without_model_path(found["model_label"]),
        "isLocal": found["is_local"],
    }
    return web.json_response(
        {"agent": found["agent"], "name": found["name"], "state": found["state"], "model": model}
    )


async def stop(request: web.Request) -> web.Response:
    """`{name}` -> `{}`: stops the running turn, if any, and sends nothing."""
    name = checked_name((await read_body(request, {"name"})).get("name"))
    await call_named(request, "stop_named", {"name": name})
    _refresh(request)
    return web.json_response({})


async def models(request: web.Request) -> web.Response:
    """`?name=` -> `{usage, refused, groups}`."""
    if set(request.query) != {"name"}:
        raise bad_request("the query takes only: name")
    name = checked_name(request.query["name"])
    menu = await call_named(request, "named_models", {"name": name})
    return web.json_response(
        {
            "usage": menu["usage"],
            "refused": menu["refused"],
            "groups": [_group(group) for group in menu["groups"]],
        }
    )


async def switch(request: web.Request) -> web.Response:
    """`{name, model, newChat?}` -> `{state: "switched"|"started", label, isLocal}`."""
    body = await read_body(request, {"name", "model", "newChat"})
    args: dict[str, Any] = {
        "name": checked_name(body.get("name")),
        "model": checked_model(body.get("model")),
    }
    is_new_chat = body.get("newChat", False)
    if not isinstance(is_new_chat, bool):
        raise bad_request("newChat must be true or false")
    if is_new_chat:
        args["new_chat"] = True
    result = await call_named(request, "switch_named", args)
    _refresh(request)
    return web.json_response(
        {
            "state": result["state"],
            "label": without_model_path(result["label"]),
            "isLocal": result["is_local"],
        }
    )


def _refresh(request: web.Request) -> None:
    request.app[SERVICES_KEY].bridge.refresh_tree()


def _group(group: dict[str, Any]) -> dict[str, Any]:
    return {
        "source": group["source"],
        "title": group["title"],
        "isLocal": group["source"] == "local",
        "how": HOW_NAMES.get(group["how"], group["how"]),
        "refused": group["refused"],
        "options": [_option(option) for option in group["options"]],
    }


def _option(option: dict[str, Any]) -> dict[str, Any]:
    return {
        "ref": option["ref"],
        "label": without_model_path(option["label"]),
        "tier": option["tier"],
        "how": HOW_NAMES.get(option["how"], option["how"]),
        "isCurrent": option["is_current"],
        "refused": option["refused"],
        "note": option["note"],
    }


ROUTES = (
    RouteSpec("POST", "/api/desktop/manager", open_manager, LOCAL),
    RouteSpec("POST", "/api/desktop/manager/stop", stop, LOCAL),
    RouteSpec("GET", "/api/desktop/manager/models", models, LOCAL),
    RouteSpec("POST", "/api/desktop/manager/model", switch, LOCAL),
)

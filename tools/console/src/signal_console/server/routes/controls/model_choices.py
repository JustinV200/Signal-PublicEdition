"""Settings > Models: the model list, the owner's settings and one row of the ranking table.

All PC only: they write files that decide which models agents run on. The settings file is
written here and read by the sessions daemon; the model list comes from the daemon, which is
not started just to answer (the page says it isn't answering, and what still saves).
"""

import asyncio
import json
import logging
from typing import Any

from aiohttp import web
from signal_jsonstate import StateFileError

from signal_console.agents import DaemonError, DaemonNotRunning
from signal_console.models import (
    ChoiceError,
    ChoiceRefused,
    RankingError,
    RowChanged,
    confirm_row,
    read_rows,
    set_row,
    settings_block,
    write_choice,
)
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY

log = logging.getLogger(__name__)

HTTP_CONFLICT = 409
MAX_URL_CHARS = 200
NOT_ANSWERING = "the sessions daemon isn't answering"
CANT_TELL = (
    "The sessions daemon isn't answering, so Signal can't tell whether another source could run."
)
LAST_SOURCE = "It's the only source that's on and can run, so it can't be turned off."
ROW_CHANGED = "That row changed. Here's the current one."
IN_USE = "the settings file is in use"
TABLE_IN_USE = "the ranking table can't be written"


async def get_catalog(request: web.Request) -> web.Response:
    """The daemon's `list_models`, each row with its `reason` from the ranking table."""
    is_fresh = request.query.get("fresh") == "1"
    reply = await _list_models(request, {"fresh": True} if is_fresh else {})
    files = request.app[SERVICES_KEY].models
    rows = await asyncio.to_thread(read_rows, files.ranking)
    for source in reply.get("sources", []):
        for model in source.get("models", []):
            row = rows.get(model.get("ranked_as"))
            model["reason"] = row.reason if row else None
    return web.json_response(reply)


async def check_local(request: web.Request) -> web.Response:
    """`{url}` -> `{state, words, server, count}`; saves nothing."""
    url = (await read_json_object(request)).get("url")
    if not isinstance(url, str) or not 0 < len(url) <= MAX_URL_CHARS:
        raise bad_request("url must be an address")
    reply = await _list_models(request, {"check_url": url})
    check = reply.get("check")
    if not isinstance(check, dict):
        return web.json_response(
            {"error": "The sessions daemon is too old to check an address. Restart it."},
            status=HTTP_CONFLICT,
        )
    return web.json_response(check)


async def choose(request: web.Request) -> web.Response:
    """`{field, value}` -> the new `settings` block; 400 a bad pick, 409 one that can't be saved."""
    body = await read_json_object(request)
    field, value = body.get("field"), body.get("value")
    services = request.app[SERVICES_KEY]
    files = services.models
    if field in ("source.claude", "source.codex", "source.local") and value is False:
        await _refuse_last_source(request, field.removeprefix("source."))
    try:
        await asyncio.to_thread(write_choice, files.choices, field, value, lock=files.lock)
    except ChoiceError as error:
        raise bad_request(str(error)) from error
    except ChoiceRefused as error:
        return web.json_response({"error": str(error)}, status=HTTP_CONFLICT)
    except (StateFileError, OSError) as error:
        log.warning("couldn't save a model setting: %s", error)
        return web.json_response({"error": IN_USE}, status=HTTP_CONFLICT)
    await services.status.refresh(read_boards=False)
    return web.json_response(await asyncio.to_thread(settings_block, files.choices))


async def rank(request: web.Request) -> web.Response:
    """`{model, tier, reason, was}` or `{model, confirm: true, was}` -> `{row}` (null: removed)."""
    body = await read_json_object(request)
    files = request.app[SERVICES_KEY].models
    model, was = body.get("model"), body.get("was")
    try:
        if body.get("confirm") is True:
            row = await asyncio.to_thread(confirm_row, files.ranking, model, was, lock=files.lock)
        else:
            row = await asyncio.to_thread(
                set_row,
                files.ranking,
                model,
                body.get("tier"),
                body.get("reason"),
                was,
                lock=files.lock,
            )
    except RankingError as error:
        raise bad_request(str(error)) from error
    except RowChanged:
        return web.json_response({"error": ROW_CHANGED}, status=HTTP_CONFLICT)
    except StateFileError as error:
        log.warning("couldn't change the ranking table: %s", error)
        return web.json_response({"error": TABLE_IN_USE}, status=HTTP_CONFLICT)
    return web.json_response({"row": None if row is None else row._asdict()})


async def _refuse_last_source(request: web.Request, name: str) -> None:
    """409 when `name` is on and no other source that's on can run.

    A source can run when it's installed and not known to be signed out. One that can't run
    itself may still go off while another is on.
    """
    try:
        reply = await request.app[SERVICES_KEY].daemon.call("list_models", start_if_down=False)
        rows = {row["source"]: row for row in reply["sources"]}
    except (DaemonError, KeyError, TypeError) as error:
        raise _conflict(CANT_TELL) from error
    others = [row for source, row in rows.items() if source != name and row.get("is_on")]
    if any(_can_run(row) for row in others) or not rows.get(name, {}).get("is_on"):
        return
    if _can_run(rows[name]) or not others:
        raise _conflict(LAST_SOURCE)


def _can_run(row: dict[str, Any]) -> bool:
    return row.get("is_installed") is True and row.get("is_signed_in") is not False


def _conflict(words: str) -> web.HTTPConflict:
    body = json.dumps({"error": words})
    return web.HTTPConflict(text=body, content_type="application/json")


async def _list_models(request: web.Request, args: dict[str, Any]) -> dict[str, Any]:
    """The daemon's `list_models`; 502 when it can't answer."""
    try:
        reply = await request.app[SERVICES_KEY].daemon.call(
            "list_models", args, start_if_down=False
        )
    except DaemonNotRunning as error:
        raise bad_gateway(DaemonError(NOT_ANSWERING)) from error
    except DaemonError as error:
        raise bad_gateway(error) from error
    return reply if isinstance(reply, dict) else {}


ROUTES = (
    RouteSpec("GET", "/api/models/catalog", get_catalog, LOCAL),
    RouteSpec("POST", "/api/models/choices", choose, LOCAL),
    RouteSpec("POST", "/api/models/check-local", check_local, LOCAL),
    RouteSpec("POST", "/api/models/ranking", rank, LOCAL),
)

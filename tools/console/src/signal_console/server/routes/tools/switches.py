"""The tool switches: GET and POST /api/tools/switches (door: local).

GET answers every switchable tool's state: set up, Active (from the cached setup status,
no process), Show tab, needs, dependents and which switches it has. POST `{tool, active?,
showTab?, withNeeds?, withDependents?}` runs `setup active` (the only setup call), patches
the cache and re-checks the switched tools in the background, asks the daemon to reload
agents (only for tools with servers or hooks), and saves Show tab (no setup, no daemon).
Show tab is refused while Active is off, and a tool without a switch is refused for it.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tools.reload import reload_agents
from signal_console.server.services import SERVICES_KEY, Services
from signal_console.server.tool_pages import ACTIVITY_DIR, ActivityLog
from signal_console.server.tool_pages.frame.registry import load_registry
from signal_console.setup_cli import SetupBusy, SetupRequestError, check_registry_id
from signal_console.setup_snapshot import StatusSnapshot, status_cache_for
from signal_console.tool_switches import (
    TOOL_SWITCHES_FILE,
    SetupFailed,
    has_active_switch,
    has_show_tab_switch,
    run_active,
    set_show_tab,
    switch_rows,
)

SWITCHES_PATH = "/api/tools/switches"


def _store_path(services: Services) -> Path:
    """.state/tool-switches.json, beside the appearance file."""
    return services.appearance_path.parent / TOOL_SWITCHES_FILE


def _error(status_class: type[web.HTTPException], text: str, **extra: Any) -> web.HTTPException:
    """A JSON `{error, ...}` response to raise."""
    return status_class(text=json.dumps({"error": text, **extra}), content_type="application/json")


async def _snapshot(services: Services) -> StatusSnapshot:
    """The cached setup status (no process while one is held); 502 when it can't be read."""
    try:
        return await status_cache_for(services.setup).snapshot()
    except SetupFailed as error:
        raise _error(web.HTTPBadGateway, f"can't read setup status: {error}") from error


def _rows(services: Services, snapshot: StatusSnapshot) -> list[dict[str, Any]]:
    """The switch rows: the snapshot, the registry's needs and descriptions, the Show tab store."""
    registry = load_registry()
    return switch_rows(
        snapshot.rows,
        {tool: facts.needs for tool, facts in registry.items()},
        {tool: facts.description for tool, facts in registry.items()},
        _store_path(services),
    )


async def get_switches(request: web.Request) -> web.Response:
    """`{tools: [row, ...], checkedAt, refreshing}`; see tool_switches/view.py for the rows."""
    services = request.app[SERVICES_KEY]
    snapshot = await _snapshot(services)
    return web.json_response(
        {
            "tools": _rows(services, snapshot),
            "checkedAt": snapshot.checked_at,
            "refreshing": status_cache_for(services.setup).is_refreshing,
        }
    )


def _flag(body: dict[str, Any], name: str) -> bool | None:
    """body[name] as a boolean, or None when absent. 400 for anything else."""
    value = body.get(name)
    if value is not None and not isinstance(value, bool):
        raise bad_request(f"{name} must be true or false")
    return value


def _check_request(body: dict[str, Any]) -> tuple[str, bool | None, bool | None]:
    """The checked (tool, active, showTab) of a POST body. 400 for a bad one."""
    try:
        tool = check_registry_id(body, "tool")
    except SetupRequestError as error:
        raise bad_request(str(error)) from error
    active, show = _flag(body, "active"), _flag(body, "showTab")
    if active is None and show is None:
        raise bad_request("name a switch: active or showTab")
    if active is not None and not has_active_switch(tool):
        raise bad_request(f"{tool} has no Active switch")
    if show is not None and not has_show_tab_switch(tool):
        raise bad_request(f"{tool} has no Show tab switch")
    return tool, active, show


async def _switch_active(
    services: Services, tool: str, turn_on: bool, body: dict[str, Any]
) -> dict[str, Any]:
    """Run `setup active`; 409 when it needs the owner's say about other tools, 400 on refusal."""
    try:
        outcome = await run_active(
            services.setup,
            tool,
            turn_on=turn_on,
            with_needs=_flag(body, "withNeeds") is True,
            with_dependents=_flag(body, "withDependents") is True,
        )
    except SetupBusy as error:
        raise _error(web.HTTPConflict, str(error)) from error
    except SetupFailed as error:
        raise _error(web.HTTPBadRequest, str(error)) from error
    if outcome.get("blocked_by"):
        raise _error(
            web.HTTPConflict,
            "other tools are involved: nothing changed",
            blockedBy=outcome["blocked_by"],
        )
    return outcome


async def _active_change(
    services: Services, tool: str, active: bool, body: dict[str, Any], reply: dict[str, Any]
) -> None:
    """Switch Active under the switch lock: one `setup active`, then patch and re-check."""
    cache = status_cache_for(services.setup)
    async with cache.switch_lock:  # a second toggle queues behind the first
        outcome = await _switch_active(services, tool, active, body)
        reply.update(switched=outcome["switched"], messages=outcome["messages"])
        if not outcome["switched"]:
            return  # nothing changed, so nothing to patch, re-read or reload
        cache.patch_active(outcome["switched"], active)
        cache.refresh_soon(outcome["switched"])  # the real state fills in later
        reply["reload"] = await reload_agents(services, outcome["switched"])


def _asked_first(tool: str) -> Callable[[dict[str, Any]], bool]:
    """A sort key that puts the asked tool's row first (the sort is stable)."""
    return lambda row: row["id"] != tool


async def post_switches(request: web.Request) -> web.Response:
    """Switch Active and/or Show tab; `{tool, active, showTab, switched, messages, reload, rows}`.

    Show tab alone runs no setup call and no daemon call. `rows` are the changed tools' rows.
    """
    services = request.app[SERVICES_KEY]
    body = await read_json_object(request)
    tool, active, show = _check_request(body)
    row = next((r for r in _rows(services, await _snapshot(services)) if r["id"] == tool), None)
    if row is None or not row["setUp"]:
        raise bad_request(f"{tool} isn't set up, so it has no switches yet")
    # Show tab needs Active on, as it will be after this request's own Active change.
    if show and not (row["active"] if active is None else active):
        raise bad_request(f"turn {tool} Active on first: Show tab only works while it's on")
    reply: dict[str, Any] = {"tool": tool, "switched": [], "messages": [], "reload": None}
    if active is not None:
        await _active_change(services, tool, active, body, reply)
    if show is not None:
        # A tiny file write with no await between its read and write, so two flips can't lose one.
        set_show_tab(_store_path(services), tool, show)
    log = ActivityLog(_store_path(services).parent / ACTIVITY_DIR)
    for label, value in (("Active", active), ("Show tab", show)):
        if value is not None:
            log.append(tool, "switched", f"{label} → {'On' if value else 'Off'}")
    held = await _snapshot(
        services
    )  # held already: no process unless another write left tools dirty
    named = {tool, *reply["switched"]}
    changed = sorted((r for r in _rows(services, held) if r["id"] in named), key=_asked_first(tool))
    return web.json_response(
        {
            **reply,
            "active": changed[0]["active"],
            "showTab": changed[0]["showTab"],
            "rows": changed,
            "checkedAt": held.checked_at,
        }
    )


ROUTES = (
    RouteSpec("GET", SWITCHES_PATH, get_switches, LOCAL),
    RouteSpec("POST", SWITCHES_PATH, post_switches, LOCAL),
)

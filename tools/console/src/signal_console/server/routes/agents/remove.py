"""Closing managers: GET /api/agent/remove-check and POST /api/agent/remove (door: local).

remove-check tells the confirm what a close would cancel or leave behind. remove stops each
manager and takes it off the tree; its worktree and branch always stay (`keep_worktree`). The
daemon's reply is rebuilt field by field, so no path or other internal field reaches a page.
A daemon that can't be reached is a 502 `{error}`.
"""

from typing import Any

from aiohttp import web

from signal_console.agents import DaemonError
from signal_console.server.routes.agents.ids import checked_agent_id
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY

MAX_AGENTS = 25  # One close request's size cap.


def _count(value: Any) -> int:
    """A daemon count as a non-negative int (0 when it isn't one)."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def _flag(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def close_check_reply(check: Any) -> dict[str, Any]:
    """The remove_check answer as the page's camelCase fields, and nothing else.

    Raises:
        DaemonError: The daemon sent something that isn't an object.
    """
    if not isinstance(check, dict):
        raise DaemonError("the sessions daemon sent no close check")
    unlanded = check.get("unlanded_commits")
    return {
        "name": _text(check.get("name")) or "",
        "pinned": check.get("pinned") is True,
        "subagentsRunning": _count(check.get("subagents_running")),
        "waits": _count(check.get("waits")),
        "hasWorktree": check.get("has_worktree") is True,
        "uncommitted": _flag(check.get("uncommitted")),
        "unlandedCommits": None if unlanded is None else _count(unlanded),
        "branch": _text(check.get("branch")),
        "target": _text(check.get("target")),
    }


async def remove_check(request: web.Request) -> web.Response:
    """`?agent=` -> what closing it would cancel (see close_check_reply)."""
    agent = checked_agent_id(request.query.get("agent"))
    try:
        check = await request.app[SERVICES_KEY].daemon.call("remove_check", {"id": agent})
        return web.json_response(close_check_reply(check))
    except DaemonError as error:
        raise bad_gateway(error) from error


def _skip_reason(agent: str, tree: dict[str, Any]) -> str | None:
    """Why this id must not be closed now under onlyInactive (None: go ahead), by a fresh tree."""
    main = tree.get("main")
    if isinstance(main, dict) and main.get("id") == agent:
        return "main can't be closed"
    managers = tree.get("managers")
    node = next((n for n in managers or [] if isinstance(n, dict) and n.get("id") == agent), None)
    if node is None:
        return "it's gone already"
    if node.get("pinned") is True:
        return "it's pinned"
    if node.get("activity") != "inactive":
        return "it's active again"
    return None


def _checked_body(body: dict[str, Any]) -> tuple[list[str], bool]:
    """The agent ids (deduplicated, in order) and the onlyInactive flag, or a 400."""
    agents = body.get("agents")
    if not isinstance(agents, list) or not 1 <= len(agents) <= MAX_AGENTS:
        raise bad_request(f"agents must be a list of 1 to {MAX_AGENTS} agent ids")
    is_only_inactive = body.get("onlyInactive", False)
    if not isinstance(is_only_inactive, bool):
        raise bad_request("onlyInactive must be true or false")
    ids = [checked_agent_id(agent, "each agent") for agent in agents]
    return list(dict.fromkeys(ids)), is_only_inactive


async def _fresh_tree(request: web.Request) -> dict[str, Any]:
    """The daemon's tree now; 502 when it can't be read."""
    try:
        tree = await request.app[SERVICES_KEY].daemon.call("tree")
        if not isinstance(tree, dict):
            raise DaemonError("the sessions daemon sent no tree")
    except DaemonError as error:
        raise bad_gateway(error) from error
    return tree


async def remove(request: web.Request) -> web.Response:
    """`{agents, onlyInactive?}` -> `{removed: [id], skipped: [{agent, reason}]}`.

    With onlyInactive each id is checked against the tree read now, so a manager that became
    active or pinned since the confirm opened is kept. One failure doesn't stop the rest.
    """
    agents, is_only_inactive = _checked_body(await read_json_object(request))
    services = request.app[SERVICES_KEY]
    removed: list[str] = []
    skipped: list[dict[str, str]] = []
    tree = await _fresh_tree(request) if is_only_inactive else None
    for agent in agents:
        reason = _skip_reason(agent, tree) if tree is not None else None
        if reason is None:
            try:
                await services.daemon.call("remove_agent", {"id": agent, "keep_worktree": True})
            except DaemonError as error:
                reason = error.public_text()
        if reason is None:
            removed.append(agent)
        else:
            skipped.append({"agent": agent, "reason": reason})
    services.bridge.refresh_tree()
    return web.json_response({"removed": removed, "skipped": skipped})


ROUTES = (
    RouteSpec("GET", "/api/agent/remove-check", remove_check, LOCAL),
    RouteSpec("POST", "/api/agent/remove", remove, LOCAL),
)

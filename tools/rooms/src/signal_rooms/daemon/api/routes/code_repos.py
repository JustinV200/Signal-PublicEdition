"""The /code/repos routes: list, link, unlink and rules for a room's linked repos.

Linking and changing rules widen what may leave the machine, so they are CONSOLE_ONLY (the CLI
reaches them only through the test-signing gate). Listing and unlinking only narrow: any caller.
"""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from signal_rooms.checks import (
    Check,
    CheckError,
    bool_field,
    check_object,
    hex_field,
    list_field,
    nullable,
    text_field,
)
from signal_rooms.choices import agreed
from signal_rooms.code.repos import (
    LinkTarget,
    RepoError,
    link_repo,
    links_in_force,
    set_rules,
    unlink_repo,
)
from signal_rooms.daemon.api.route_types import CONSOLE_ONLY, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.store import StoreError, get_room

MAX_PATH_CHARS = 4096
MAX_PATTERN_CHARS = 200
MAX_RULE_ITEMS = 256
_ROOM: dict[str, Check] = {"room": hex_field(64)}
_REPO: dict[str, Check] = {**_ROOM, "repo": hex_field(16)}
_PATTERNS = list_field(text_field(MAX_PATTERN_CHARS), MAX_RULE_ITEMS)
_RULES: dict[str, Check] = {
    "shared": bool_field(),
    "branches": nullable(_PATTERNS),
    "folders": nullable(_PATTERNS),
    "exclude": _PATTERNS,
}


def _run(
    context: DaemonContext,
    body: dict[str, Any],
    required: Mapping[str, Check],
    action: Callable[[dict[str, Any]], dict[str, Any]],
    optional: Mapping[str, Check] | None = None,
) -> dict[str, Any]:
    """Check the body, confirm the room exists, run `action(body)`; refusals become ServiceError."""
    try:
        data = check_object(body, required, optional)
        if get_room(context.state_dir, data["room"]) is None:
            raise ServiceError(f"no room {data['room']}")
        return action(data)
    except (CheckError, StoreError, RepoError) as error:
        raise ServiceError(str(error)) from error


def _list(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    def action(data: dict[str, Any]) -> dict[str, Any]:
        with agreed(context.components.get("sync"), data["room"]) as agreement:
            repos = links_in_force(context.state_dir, data["room"], agreement)
        return {"repos": [repo.to_json() for repo in repos]}

    return _run(context, body, _ROOM, action)


def _link(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    def action(data: dict[str, Any]) -> dict[str, Any]:
        engine, room_id = context.components.get("sync"), data["room"]
        with agreed(engine, room_id) as agreement:
            target = LinkTarget(context.state_dir, room_id, agreement)
        # Outside the lock: git on a slow disk must not hold up the room.
        repo = link_repo(
            target,
            Path(data["path"]),
            data.get("remote_name", "origin"),
            hold=lambda: agreed(engine, room_id),
        )
        return {"repo": repo.to_json()}

    required = {**_ROOM, "path": text_field(MAX_PATH_CHARS)}
    return _run(context, body, required, action, {"remote_name": text_field(64)})


def _unlink(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    def action(data: dict[str, Any]) -> dict[str, Any]:
        unlink_repo(context.state_dir, data["room"], data["repo"])
        return {"unlinked": data["repo"]}

    return _run(context, body, _REPO, action)


def _rules(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    def action(data: dict[str, Any]) -> dict[str, Any]:
        changes = {name: value for name, value in data.items() if name in _RULES}
        with agreed(context.components.get("sync"), data["room"]) as agreement:
            target = LinkTarget(context.state_dir, data["room"], agreement)
            return {"repo": set_rules(target, data["repo"], changes).to_json()}

    return _run(context, body, _REPO, action, _RULES)


ROUTES = [
    Route("/code/repos/list", _list),
    Route("/code/repos/link", _link, CONSOLE_ONLY),
    Route("/code/repos/unlink", _unlink),
    Route("/code/repos/rules", _rules, CONSOLE_ONLY),
]

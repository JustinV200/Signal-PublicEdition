"""The /skills routes: list, review and preview room skills; approve and import them.

Approve, unapprove, auto-approve and import are CONSOLE_ONLY: they decide what runs on this PC,
and import copies a local folder to every member. `/skills/test/run` returns the text a run would
get, for the live proof; it also refuses unless the test-signing gate is on.
"""

import logging
from collections.abc import Callable
from typing import Any

from signal_rooms.checks import (
    Check,
    CheckError,
    bool_field,
    check_object,
    hex_field,
    one_of,
    text_field,
)
from signal_rooms.daemon.api.route_types import ANY_CALLER, CONSOLE_ONLY, Caller, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import SAVE_FAILED, ServiceError
from signal_rooms.skills import (
    PREVIEW_OPS,
    RoomSkills,
    SkillRefused,
    import_skill,
    prepare_run,
    room_skills_for,
    skill_block,
)
from signal_rooms.store import StoreError

log = logging.getLogger(__name__)
MAX_FOLDER_CHARS = 1000
_MAX_NAME_CHARS = 255  # wider than a skill name, so a bad one is refused in words
_ROOM = {"room": hex_field(64)}
_NAME = text_field(_MAX_NAME_CHARS)
_NAMED = {**_ROOM, "name": _NAME}
_PINNED = {**_NAMED, "digest": hex_field(64)}

Action = Callable[[RoomSkills, dict[str, Any]], dict[str, Any]]


def _route(
    path: str,
    required: dict[str, Check],
    action: Action,
    optional: dict[str, Check] | None = None,
    callers: frozenset[Caller] = CONSOLE_ONLY,
) -> Route:
    """A route that checks its body, runs `action` and turns refusals into ServiceError."""

    def handler(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
        try:
            data = check_object(body, required, optional)
            return action(room_skills_for(context), data)
        except (SkillRefused, CheckError, StoreError) as error:
            raise ServiceError(str(error)) from error
        except OSError as error:  # its text holds local paths: log it, don't send it
            log.warning("skills: %s", error)
            raise ServiceError(SAVE_FAILED) from error

    return Route(path, handler, callers)


def _import(skills: RoomSkills, data: dict[str, Any]) -> dict[str, Any]:
    return import_skill(
        skills,
        data["room"],
        data["folder"],
        data["name"],
        data["digest"],
        data.get("replace", False),
    )


def _test_run(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    """What a run of the skill would get (the live proof); gate required."""
    if not context.test_signing:
        raise ServiceError("test signing is off")
    try:
        data = check_object(body, _NAMED)
        run = prepare_run(room_skills_for(context), data["room"], data["name"])
        return {"digest": run.digest, "how": run.how, "block": skill_block(run, "")}
    except (SkillRefused, CheckError, StoreError, OSError) as error:
        raise ServiceError(str(error)) from error


ROUTES = [
    _route("/skills/list", _ROOM, lambda s, a: s.rows(a["room"]), callers=ANY_CALLER),
    _route(
        "/skills/review",
        _NAMED,
        lambda s, a: s.review(a["room"], a["name"]),
        callers=ANY_CALLER,
    ),
    _route(
        "/skills/preview",
        {**_ROOM, "op": one_of(*PREVIEW_OPS)},
        lambda s, a: s.preview(a["room"], a["op"], a.get("name"), a.get("digest")),
        {"name": _NAME, "digest": hex_field(64)},
        callers=ANY_CALLER,
    ),
    _route("/skills/approve", _PINNED, lambda s, a: s.approve(a["room"], a["name"], a["digest"])),
    _route("/skills/unapprove", _NAMED, lambda s, a: s.unapprove(a["room"], a["name"])),
    _route(
        "/skills/auto-approve",
        {**_ROOM, "on": bool_field()},
        lambda s, a: s.set_auto_approve(a["room"], a["on"]),
    ),
    _route(
        "/skills/import",
        {**_PINNED, "folder": text_field(MAX_FOLDER_CHARS)},
        _import,
        {"replace": bool_field()},
    ),
    Route("/skills/test/run", _test_run, CONSOLE_ONLY),
]

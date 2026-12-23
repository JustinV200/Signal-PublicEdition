"""The /code/ask routes: send a question to a member's agent and read the answer.

They sign nothing, so any caller may use them. What comes back was written on the other member's
machine: the CLI frames it as data.
"""

from collections.abc import Callable
from typing import Any

from signal_rooms.checks import CheckError, check_object, hex_field
from signal_rooms.code.ask import AskError, fetch_answer, send_question
from signal_rooms.daemon.api.route_types import Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError

_ROOM_AND_MEMBER = {"room": hex_field(64), "member": hex_field(64)}
_ASK_ID = hex_field(32)
_REPO = hex_field(16)


def _is_text(value: object) -> str | None:
    """Any string; send_question checks the size and characters."""
    return None if isinstance(value, str) else "must be text"


def _run(
    body: dict[str, Any], required: dict, action: Callable[[dict[str, Any]], dict[str, Any]]
) -> dict[str, Any]:
    """Check the body (`repo` is optional on send) and word every refusal."""
    try:
        optional = {"repo": _REPO} if "question" in required else None
        return action(check_object(body, required, optional))
    except (AskError, CheckError) as error:
        raise ServiceError(str(error)) from error


def _send(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    def action(data: dict[str, Any]) -> dict[str, Any]:
        engine = context.component("sync")
        ask_id = send_question(
            engine, data["room"], data["member"], data["question"], data.get("repo")
        )
        return {"ask": ask_id}

    return _run(body, {**_ROOM_AND_MEMBER, "question": _is_text}, action)


def _result(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    def action(data: dict[str, Any]) -> dict[str, Any]:
        engine = context.component("sync")
        return fetch_answer(engine, data["room"], data["member"], data["ask"])

    return _run(body, {**_ROOM_AND_MEMBER, "ask": _ASK_ID}, action)


ROUTES = [Route("/code/ask/send", _send), Route("/code/ask/result", _result)]

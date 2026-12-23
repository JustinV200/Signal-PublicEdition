"""What you say and do in a room: chat, the room agent's side calls, typing, a skill turned off.

Part of rooms/actions/plain. Message text goes to the daemon as typed and into no row or log.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.rooms import flag_field, is_hex, text_field
from signal_console.rooms.actions.model import Action, Call, unreadable
from signal_console.rooms.actions.one_call import Field, plain
from signal_console.rooms.actions.take_back import take_back
from signal_console.rooms.actions.takes import message_value
from signal_console.rooms.shapes import SKILL_NAME_CHARS, iso


def _hash(path: str, raw: Mapping[str, Any]) -> str:
    if not is_hex(raw.get("hash"), 64):
        raise unreadable(path)
    return raw["hash"]


def _posted(raw: Mapping[str, Any]) -> dict[str, Any]:
    return {"hash": _hash("/chat/send", raw), "at": iso(raw.get("ts"))}


def _asked(raw: Mapping[str, Any]) -> dict[str, Any]:
    runner = raw.get("runner")
    return {"hash": _hash("/agent/ask", raw), "runner": runner if is_hex(runner, 64) else None}


async def _unapprove(call: Call) -> dict[str, Any]:
    name = text_field(call.body, "name", SKILL_NAME_CHARS)
    await take_back(call, "/skills/unapprove", {"room": call.room, "name": name})
    return {}


_TEXT = Field("text", "text", message_value)

ACTIONS = (
    plain("{room}/chat", "/chat/send", _TEXT, reply=_posted),
    plain("{room}/ask", "/agent/ask", _TEXT, reply=_asked),
    plain("{room}/compact", "/agent/compact", changed=("agent",)),
    plain("{room}/clear", "/agent/clear", fixed={"confirm": True}, changed=("agent", "thread")),
    plain("{room}/typing", "/presence/typing", Field("typing", "typing", flag_field)),
    Action("{room}/skill-unapprove", frozenset({"name"}), _unapprove, ("skills",)),
)

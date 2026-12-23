"""Making a room. Its recovery code is only in this reply: no row, log or event holds it.

Part of rooms/actions/plain. The email is saved first, and nothing after the daemon made the
room may fail the reply, or the code would be lost.
"""

import logging
from typing import Any

from signal_console.rooms import choice_field, text_field
from signal_console.rooms.actions.model import Action, Call
from signal_console.rooms.actions.plain.email import consented_email, save_email
from signal_console.rooms.power import NAME_CUT, said

MODES = ("full_trust", "secure", "read_only_agent", "chat_only")
MAX_NAME_CHARS = 64

log = logging.getLogger(__name__)


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


async def _create(call: Call) -> dict[str, Any]:
    name = text_field(call.body, "name", MAX_NAME_CHARS)
    mode = choice_field(call.body, "mode", MODES)
    await save_email(call, consented_email(call.body))
    raw = await call.write("/join/create", {"name": name, "mode": mode})
    code = _text(raw.get("recovery_code"))
    if code is None:  # the room is made all the same
        log.warning("rooms daemon /join/create: no recovery code in the reply")
    call.record("created", "Made a room. " + said("Room", name, NAME_CUT))
    return {
        "room": _text(raw.get("room")) or "",
        "name": _text(raw.get("name")) or name,
        "folder": _text(raw.get("folder")) or "",
        "recoveryCode": code,
        "recoveryKey": _text(raw.get("recovery_key")),
    }


ACTION = Action("create", frozenset({"name", "mode", "email", "emailConsent"}), _create, ("list",))

"""The recovery code that waits to be saved, and "I saved it" (contract Amendments 2, 55, 57).

Part of rooms/actions/plain. The code is a secret: it is only in the reply to the page. No
activity row, log line, event or error holds it, so neither action calls `call.record`.
"""

from typing import Any

from signal_console.rooms import RoomsError, hex_field, is_hex
from signal_console.rooms.actions.model import Action, Call

NO_ANSWER_WORDS = "The rooms daemon didn't answer. Try again in a moment."
UNREAD_WORDS = "The rooms daemon's answer couldn't be read. Try again in a moment."


async def _code(call: Call) -> dict[str, Any]:
    try:
        raw = await call.service.client.read("/admin/recovery/code", {"room": call.room})
    except RoomsError as error:
        # The write routes' words for these say something wasn't sent, and this only reads.
        if error.code in ("daemon_timeout", "daemon_error"):
            raise RoomsError(409, "busy", NO_ANSWER_WORDS) from None
        raise
    code, key = raw.get("code"), raw.get("key")
    if isinstance(code, str) and code:
        # Handed on whatever the key is: a daemon with no key deletes the code as it answers.
        return {"recoveryCode": code, "recoveryKey": key if is_hex(key, 64) else None}
    if code is None and "code" in raw:
        return {"recoveryCode": None, "recoveryKey": None}
    # Anything else must not read as "no code is waiting".
    raise RoomsError(409, "busy", UNREAD_WORDS)


async def _saved(call: Call) -> dict[str, Any]:
    key = hex_field(call.body, "key")
    raw = await call.write("/admin/recovery/saved", {"room": call.room, "key": key})
    # `{}` is a yes (Amendment 55); Amendment 2's `{saved: false}` is still passed on.
    return {"saved": raw.get("saved") is not False}


ACTIONS = (
    Action("{room}/recovery-code", frozenset(), _code),
    Action("{room}/recovery-saved", frozenset({"key"}), _saved, ("head",)),
)

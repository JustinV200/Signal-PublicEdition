"""The /chat routes: send a chat line and list the chat or agent thread.

`/chat/send` signs, so it is CONSOLE_ONLY (the CLI token reaches it only through the test-signing
gate). `/chat/list` only reads, so any caller may use it. A sent line also ends our "typing"
shown to others, when the `presence` component is running.
"""

from typing import Any

from signal_rooms.chat import DEFAULT_PAGE, MAX_PAGE, ChatError, page
from signal_rooms.checks import CheckError, check_object, hex_field, int_field, one_of, text_field
from signal_rooms.daemon.api.route_types import CONSOLE_ONLY, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.store import StoreError

MAX_CURSOR_CHARS = 100
_ROOM = hex_field(64)


def _is_text(value: object) -> str | None:
    """Any string; the chat rules (size, characters) are checked where the text is cleaned."""
    return None if isinstance(value, str) else "must be text"


def _send(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    try:
        data = check_object(body, {"room": _ROOM, "text": _is_text})
        record = context.component("chat").send(data["room"], data["text"])
    except (ChatError, CheckError, StoreError) as error:
        raise ServiceError(str(error)) from error
    presence = context.components.get("presence")
    if presence is not None:
        presence.stop_typing(data["room"])  # never raises, so a sent line stays sent
    return {"hash": record.hash, "ts": record.body["ts"]}


def _list(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    optional = {
        "thread": one_of("chat", "agent"),
        "before": text_field(MAX_CURSOR_CHARS),
        "limit": int_field(1, MAX_PAGE),
    }
    try:
        data = check_object(body, {"room": _ROOM}, optional)
        chat = context.component("chat")
        thread = chat.thread(data["room"], data.get("thread", "chat"))
        result = page(thread, data.get("before"), data.get("limit", DEFAULT_PAGE))
    except (ChatError, CheckError, StoreError) as error:
        raise ServiceError(str(error)) from error
    labels = chat.labels()
    return {
        "messages": [chat.message_json(m, labels) for m in result.messages],
        "next": result.next,
        "skipped": thread.skipped,
    }


ROUTES = [
    Route("/chat/send", _send, CONSOLE_ONLY),
    Route("/chat/list", _list),
]

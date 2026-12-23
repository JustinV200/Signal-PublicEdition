"""Build and parse the fields of chat items and of a new ask. Peer fields are untrusted.

Part of chat/. A chat item is `{"text"}`. The agent items' shapes are in chat/agent/.
"""

from signal_rooms.chat.text import (
    MAX_CHAT_BYTES,
    ChatError,
    clean_outgoing,
    text_problem,
)
from signal_rooms.checks import is_hex


def chat_fields(text: object) -> dict:
    """The fields of a new chat item.

    Raises:
        ChatError: The text can't be sent.
    """
    return {"text": clean_outgoing(text)}


def ask_fields(text: object, runner: str) -> dict:
    """The fields of a new ask that the member `runner` is to run.

    Raises:
        ChatError: The text can't be sent, or `runner` isn't a member key.
    """
    if not is_hex(runner):
        raise ChatError("the runner must be a member key")
    return {"kind": "ask", "text": clean_outgoing(text), "runner": runner}


def parse_chat(fields: object) -> str | None:
    """The message text of chat fields, or None unless they are exactly `{"text"}` and valid."""
    if not isinstance(fields, dict) or set(fields) != {"text"}:
        return None
    text = fields["text"]
    return text if text_problem(text, MAX_CHAT_BYTES) is None else None

"""Which lines of a thread's newest page are new, and when the page must be read again. Pure.

Part of rooms/bridge. A message can sort before one already shown (senders claim their own
times), so new means "not in the last page", not "after the last line".
"""

from dataclasses import dataclass, field
from typing import Any

from signal_console.rooms import is_hex
from signal_console.rooms.shapes.fields import rows


@dataclass(frozen=True)
class ChatChange:
    """`new`: the page's unseen /chat/list messages, oldest first. `reload`: lines went away."""

    new: list[dict[str, Any]] = field(default_factory=list)
    reload: bool = False


def messages_of(page: dict[str, Any]) -> list[dict[str, Any]]:
    """The page's messages that have a hash."""
    return [row for row in rows(page.get("messages")) if is_hex(row.get("hash"), 64)]


def compare(known: list[str], page: dict[str, Any]) -> ChatChange:
    """Compare a /chat/list reply with `known`, the last page's hashes in order."""
    messages = messages_of(page)
    present = {row["hash"] for row in messages}
    if known:
        kept = [item for item in known if item in present]
        if not kept:
            return ChatChange(reload=True)
        # With older pages left, lines before the first kept one only scrolled off.
        start = 0 if page.get("next") is None else known.index(kept[0])
        if any(item not in present for item in known[start:]):
            return ChatChange(reload=True)  # a Clear, or a line the room now refuses
    seen = set(known)
    return ChatChange([row for row in messages if row["hash"] not in seen])

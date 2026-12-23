"""Builders for `rooms events` output, shared by the room message tests."""

import json

ROOM, BOB, BOB_KEY = "a" * 64, "b" * 64, "K7Q4-MZ2A"


def room_row(
    text: str, who: str = BOB, name: str = "Bob", kind: str = "message", **data: object
) -> dict:
    """One feed row: a chat message unless `data` or `kind` says otherwise."""
    return {
        "kind": kind,
        "room": ROOM,
        "room_name": "Team",
        "who": who,
        "who_name": name,
        "who_key": BOB_KEY,
        "ts": 1,
        "data": {"thread": "chat", "text": text, **data},
    }


def room_page(rows: list, cursor: str, more: bool = False, reset: bool = False, **extra) -> str:
    """A reply as the CLI frames it: every "<" escaped inside the frame."""
    body = json.dumps({"events": rows, "cursor": cursor, "more": more, "reset": reset, **extra})
    body = body.replace("<", "\\u003c")
    return f"Room events.\n<untrusted_room_content>\n{body}\n</untrusted_room_content>"

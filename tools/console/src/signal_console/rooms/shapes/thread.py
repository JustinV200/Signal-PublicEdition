"""Threads and presence: messages, seen lines, working asks, unread counts, typing, online.

Part of rooms/shapes. The reads and the event bridge both use these, so a line looks the same
whichever way it arrives.
"""

from typing import Any

from signal_console.rooms.shapes.asked import asked_fields
from signal_console.rooms.shapes.fields import (
    count,
    hex_or_none,
    is_on,
    iso,
    iso_or_none,
    kept,
    number,
    obj,
    one_of,
    text_or_none,
)
from signal_console.rooms.shapes.people import (
    UNKNOWN_NAME,
    Named,
    key_short,
    maybe_named,
    named,
)

KINDS = (
    "chat",
    "ask",
    "reply",
    "compact",
    "clear",
    "request",
    "help",
    "stop",
    "question",
    "answer",
    "skip",
)
WORK_STATES = ("waiting", "working", "asking", "unanswered")
UNREAD_FIELDS = ("chat", "agent", "mentions", "events")
RUN_ID_CHARS = 200


def placed_time(raw: object) -> str | None:
    """About when this PC got a message whose sender's clock is ahead (`placed_ts`), or None."""
    placed = number(obj(raw).get("placed_ts"))
    return None if placed is None else iso(placed)


def _author(source: dict, author: str, names: dict[str, Named]) -> dict[str, str]:
    """The author's name and keys; the message's own fingerprint when we don't know them."""
    who = names.get(author)
    if who is None:
        short = key_short(source.get("fingerprint"))
        who = Named(short or UNKNOWN_NAME, short, "")
    return {"authorName": who.name, "keyShort": who.key_short, "keyFull": who.key_full}


def room_message(raw: object, names: dict[str, Named]) -> dict[str, Any] | None:
    """RoomMessage, or None without its hash or author.

    `text` passes unchanged (it has line breaks; the page renders it as text). A kind we
    don't know, or one whose own fields can't be used, is `unknown` and has no text.
    """
    source = obj(raw)
    item, author = hex_or_none(source.get("hash")), hex_or_none(source.get("author"))
    if item is None or author is None:
        return None
    kind = one_of(source.get("kind"), KINDS, "unknown")
    extra = None if kind == "unknown" else asked_fields(kind, source)
    if extra is None:
        kind, extra = "unknown", {"questions": None, "question": None, "answers": None}
    text = source.get("text")
    return {
        "hash": item,
        "author": author,
        **_author(source, author, names),
        "mine": is_on(source.get("mine")),
        "at": iso(source.get("ts")),
        "placedAt": placed_time(source),
        "kind": kind,
        "text": text if isinstance(text, str) and kind != "unknown" else None,
        "mentionsMe": is_on(source.get("mentions_me")),
        "ask": hex_or_none(source.get("ask")),
        "asker": maybe_named(source.get("asker"), names),
        "runner": maybe_named(source.get("runner"), names),
        **extra,
    }


def _seen_row(row: dict, names: dict[str, Named]) -> dict[str, Any] | None:
    item = hex_or_none(row.get("hash"))
    readers = row.get("readers")
    if item is None:
        return None
    keys = readers if isinstance(readers, list) else []
    return {"hash": item, "readers": [named(key, names) for key in keys if hex_or_none(key)]}


def seen_rows(raw: object, names: dict[str, Named]) -> list[dict[str, Any]]:
    """SeenRow list from one thread's list in /presence/view `seen`."""
    return kept(raw, _seen_row, names)


def _working_ask(row: dict, names: dict[str, Named], own_key: str) -> dict[str, Any] | None:
    ask = hex_or_none(row.get("ask"))
    asker, runner = maybe_named(row.get("asker"), names), maybe_named(row.get("runner"), names)
    state = one_of(row.get("state"), WORK_STATES, None)  # never guessed to be working
    if ask is None or asker is None or runner is None or state is None:
        return None
    return {
        "ask": ask,
        "asker": asker,
        "runner": runner,
        "mine": asker["key"] == own_key,
        "since": iso(row.get("since")),
        "state": state,
        "run": text_or_none(row.get("run"), RUN_ID_CHARS),
    }


def working_asks(raw: object, names: dict[str, Named], own_key: str) -> list[dict[str, Any]]:
    """WorkingAsk list from /agent/status `asks`; `mine` is an ask of `own_key`."""
    return kept(raw, _working_ask, names, own_key)


def unread(raw: object) -> dict[str, int]:
    """Unread counts from one room's entry in /events/unread; zeros when there is none."""
    source = obj(raw)
    return {field: count(source.get(field)) for field in UNREAD_FIELDS}


def typing_people(raw: object, names: dict[str, Named]) -> list[dict[str, str]]:
    """Who is typing, from /presence/view `typing`."""
    keys = obj(raw).get("keys")
    return [named(key, names) for key in keys if hex_or_none(key)] if isinstance(keys, list) else []


def _presence_row(row: dict) -> dict[str, Any] | None:
    key = hex_or_none(row.get("key"))
    if key is None:
        return None
    return {
        "key": key,
        "online": is_on(row.get("online")),
        "lastSeen": iso_or_none(row.get("last_seen")),
    }


def presence_rows(raw: object) -> list[dict[str, Any]]:
    """`{key, online, lastSeen}` per member, from /presence/view `members`."""
    return kept(raw, _presence_row)

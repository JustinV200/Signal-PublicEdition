"""The frame types members swap over the msg link, and the exact body schema of each.

Later units may add fields to a type here in their own wave; the envelope (frame.py)
never changes. A signed record inside a frame is only shape-checked here (RECORD): its
signature is checked by the feature with signing.verify_record.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from signal_rooms.checks import (
    Check,
    any_object,
    b64_field,
    bool_field,
    hex_field,
    int_field,
    list_field,
    object_field,
    one_of,
    text_field,
)

CHUNK_MAX = 512 * 1024  # file bytes per chunk frame

HASH = hex_field()  # sha256 hex
KEY = hex_field()  # identity public key hex
ITEM_HEAD = object_field({"author": KEY, "aseq": int_field(), "hash": HASH})
AFTER = object_field({"author": KEY, "aseq": int_field()})
RECORD = any_object()  # a signed record; verified by the feature, not here
EMPTY: Mapping[str, Check] = {}

_HEADS: Mapping[str, Check] = {
    "log": list_field(HASH, 64),
    "items": list_field(ITEM_HEAD, 1024),
}


@dataclass(frozen=True)
class FrameType:
    """One frame type: whether it names a room, and its request and ok-reply bodies."""

    name: str
    room_required: bool  # True: "room" is a 64-hex room id; False: "room" must be null
    request: Mapping[str, Check]  # exact keys of the request body "b"
    reply: Mapping[str, Check]  # exact keys of an ok reply's "b"


def _room(name: str, request: Mapping[str, Check], reply: Mapping[str, Check]) -> FrameType:
    return FrameType(name, True, request, reply)


_TYPES = [
    _room("heads", _HEADS, _HEADS),
    _room(
        "want_entries",
        # have: the asker's log tips, so the server can leave out entries the asker holds
        {"hashes": list_field(HASH, 256, 1, unique=True), "have": list_field(HASH, 64)},
        {"entries": list_field(RECORD, 256)},
    ),
    _room(
        "want_items",
        # after: per-author catch-up; hashes: fetch by hash (missing links and fields)
        {
            "after": list_field(AFTER, 64),
            "hashes": list_field(HASH, 256, unique=True),
            "limit": int_field(1, 256),
        },
        {"items": list_field(RECORD, 256)},
    ),
    _room(
        "notify",
        {"log": list_field(HASH, 64), "items": list_field(ITEM_HEAD, 64)},
        EMPTY,
    ),
    _room(
        "chunk",
        {"sha256": HASH, "offset": int_field(), "length": int_field(1, CHUNK_MAX)},
        {"sha256": HASH, "offset": int_field(), "data": b64_field(CHUNK_MAX)},
    ),
    _room("typing", {"typing": bool_field()}, EMPTY),
    _room(
        "receipt",
        {"thread": one_of("chat", "agent"), "author": KEY, "aseq": int_field()},
        EMPTY,
    ),
    FrameType("presence", False, {"online": bool_field()}, EMPTY),
    _room(
        "rpc",
        {"method": text_field(32, r"[a-z][a-z0-9_]*"), "args": any_object()},
        {"result": any_object()},
    ),
    # repo: the linked repo's id; have: the receiver's git commit id (sha1 is 40 hex, sha256 is 64)
    _room(
        "rebuild_wip",
        {"repo": hex_field(16), "have": text_field(64, r"[0-9a-f]{40}([0-9a-f]{24})?")},
        EMPTY,
    ),
]

FRAME_TYPES: Mapping[str, FrameType] = {t.name: t for t in _TYPES}

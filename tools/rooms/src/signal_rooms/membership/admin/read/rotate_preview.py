"""What a rotate would undo, before the recovery code is typed.

Part of membership/admin/read; preview.py calls it. A rotate is replayed for real, with an
unsigned stand-in in place of the entry the recovery key would sign (the replay reads the key and
the body, not the signature), so this shows what the real one does to the same log.
"""

import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from signal_rooms.log.recovery import new_recovery
from signal_rooms.membership.admin.change_words import change_lines
from signal_rooms.membership.admin.deps import AdminDeps, AdminError
from signal_rooms.membership.admin.read.log_rows import MAX_LIMIT, placed_row
from signal_rooms.membership.admin.sign.rotate import (
    PICK_ENTRY_TEXT,
    refuse_pending,
    rotate_fields,
)
from signal_rooms.membership.entry_parent import EntryRefused, Placement, check_rotate
from signal_rooms.membership.log_copy import LogCopy, copy_log
from signal_rooms.sync import OpenRoom

KEY_BYTES = 32
RECALL_TEXT = "Data already synced to anyone the voided entries admitted can't be recalled."


@dataclass(frozen=True)
class _StandIn:
    """The rotate as the replay reads it. Never stored or sent."""

    hash: str
    author: str
    body: Mapping[str, Any]


@dataclass(frozen=True)
class RotatePreview:
    """`reason` is why the rotate would be refused, or None; `voids` are log rows, oldest first
    (the newest MAX_LIMIT)."""

    reason: str | None
    lines: list[str]
    voids: list[dict[str, Any]]


def _stand_in(deps: AdminDeps, room: OpenRoom, fields: Mapping[str, Any]) -> _StandIn:
    """The rotate `fields` ask for, with a made-up new key if they don't name one."""
    parent, new_key = str(fields.get("parent")), fields.get("new_key")
    signed = rotate_fields(
        room,
        new_recovery().commit["public_key"] if new_key is None else new_key,
        parent,
        fields.get("last_item"),
        new_recovery().commit,
    )
    envelope = {"room": room.room_id, "seq": 1, "ts": int(deps.clock()), "parent": parent}
    author = (room.view.current().recovery_key or {}).get("public_key", "")
    body = {**signed, **envelope, "op": "rotate_owner_key"}
    return _StandIn(secrets.token_hex(KEY_BYTES), author, body)


def _void_rows(room: LogCopy, undone: tuple[str, ...]) -> list[dict[str, Any]]:
    """The rows of the undone entries. `depends` marks one the old key didn't sign: it falls
    because it needed a voided entry."""
    old_key = room.view.current().owner
    rows = [placed_row(room.log.get(h), room.view.position(h)) for h in undone]
    return [{**row, "depends": row["author"] != old_key} for row in rows]


def _rejected(room: OpenRoom, stand_in: _StandIn) -> int:
    """How many of the old key's items come after the cut-off; the caller holds the lock."""
    old_key = room.view.current().owner
    heads = [h for h in room.items.store.heads() if h["author"] == old_key]
    return max(0, heads[0]["aseq"] - (stand_in.body["last_aseq"] or 0)) if heads else 0


def _lines(
    rotate: Placement[_StandIn], voids: list[dict], rejected: int, names: Mapping[str, str]
) -> list[str]:
    """The warnings: undone entries, what else changes, rejected items, data that stays out."""
    depends = sum(row["depends"] for row in voids)
    lines = ["These entries by the old key will be voided:"] if len(voids) > depends else []
    if len(voids) > MAX_LIMIT:
        lines = [f"{len(voids)} entries will be undone. The newest {MAX_LIMIT}:"]
    if depends:
        lines.append(f"{depends} entries by other people fall too, because they depended on them.")
    lines += change_lines(rotate.changes, names)
    if rejected:
        kept = rotate.record.body["last_aseq"] or 0
        lines.append(
            f"{rejected} items by the old key after aseq {kept} will be rejected; "
            "file versions among them roll back."
        )
    return [*lines, RECALL_TEXT]


def preview_rotate(
    deps: AdminDeps, room: OpenRoom, fields: Mapping[str, Any], names: Mapping[str, str]
) -> RotatePreview:
    """What the rotate in `fields` (`parent`, optional `new_key` and `last_item`) would do.

    Raises:
        AdminError: a room we haven't joined yet, or a `parent` that isn't a placed log entry.
    """
    refuse_pending(room)
    with room.lock:
        if not room.view.is_placed(str(fields.get("parent"))):
            raise AdminError(PICK_ENTRY_TEXT)
        try:
            stand_in = _stand_in(deps, room, fields)
        except AdminError as refusal:
            return RotatePreview(str(refusal), [], [])
        rejected, copy = _rejected(room, stand_in), copy_log(room)
    try:  # without the lock: replaying a long log takes a while
        rotate = check_rotate(copy, stand_in)
    except EntryRefused as refusal:
        return RotatePreview(str(refusal), [], [])
    voids = _void_rows(copy, rotate.undone)
    return RotatePreview(None, _lines(rotate, voids, rejected, names), voids[-MAX_LIMIT:])

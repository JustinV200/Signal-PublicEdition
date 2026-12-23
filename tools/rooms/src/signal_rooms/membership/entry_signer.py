"""Signs this install's log entries: seq, parent, trial replay, then append.

Part of membership. Shared by join (U13b) and admin (U14): nothing else builds a log entry.
The check is a replay of the stored log plus the draft (entry_parent.py), not only the rules on
today's state: a draft changes the order itself (its parent chain is placed ahead of rivals, and a
rotate voids entries), so an entry dropped today can win and turn against the draft. Refusing it
here, before the append, keeps a single-use recovery code unspent.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from signal_rooms.identity import LoadedIdentity
from signal_rooms.log import LOG_KIND, EntryError, validate_entry
from signal_rooms.log.recovery import ROOM_RULES
from signal_rooms.log.rules import RoomRules
from signal_rooms.membership.entry_judge import Change
from signal_rooms.membership.entry_parent import (
    EntryRefused,
    Placement,
    check_rotate,
    place_draft,
)
from signal_rooms.membership.log_copy import LoggedRoom
from signal_rooms.membership.must_follow import Unsigned
from signal_rooms.membership.owner_beside import owner_beside
from signal_rooms.signing import RecordError, SignedRecord, sign_record
from signal_rooms.store import FolderGone
from signal_rooms.sync import OpenRoom, SyncEngine


@dataclass(frozen=True)
class Draft:
    """What to sign. `finish(body) -> body` runs on the built body before signing (it adds a
    recovery signature), once per parent tried. `parent` fixes the parent (a rotate builds on the
    last entry the owner trusts). `precheck=False` skips the trial replay (test signing only).
    `rules` are ROOM_RULES except in a preview."""

    op: str
    fields: Mapping[str, Any]
    ts: int
    finish: Callable[[dict], dict] | None = None
    parent: str | None = None
    precheck: bool = True
    rules: RoomRules = ROOM_RULES


OWNER_LEAVES_OPS = frozenset({"transfer", "step_down", "leave"})  # how an owner hands over


def _public_hex(key: Ed25519PrivateKey) -> str:
    return key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def _next_seq(room: LoggedRoom, author: str) -> int:
    """1 + the highest seq among `author`'s entries in the room's log."""
    seqs = (
        record.body["seq"]
        for entry_hash in room.log.hashes()
        if (record := room.log.get(entry_hash)) is not None and record.author == author
    )
    return max(seqs, default=0) + 1


def plan_entry(room: LoggedRoom, key: Ed25519PrivateKey, draft: Draft) -> Placement[SignedRecord]:
    """Build, sign and trial-replay an entry; the caller holds `room.lock`, or passes a copy of the
    log (a preview). The entry is not stored. Returns it with whatever else it would change (see
    entry_parent.py for the rule).

    Raises:
        EntryRefused: the schema or the rules refuse it (the rules' reason, in words), or a
            concurrent change stands in the way (CONFLICT_TEXT).
    """
    if room.view.room_id is None or room.view.head is None:
        raise EntryRefused("the room has no log yet")
    # The envelope is built here, not by make_entry_body: a recovery-signed op's schema needs
    # `recovery_sig`, which `finish` adds, so the body only validates after `finish`.
    author = _public_hex(key)
    envelope = {
        **draft.fields,
        "room": room.view.room_id,
        "seq": _next_seq(room, author),
        "ts": draft.ts,
        "op": draft.op,
    }

    def sign_at(at: str) -> SignedRecord:
        body = {**envelope, "parent": at}
        if draft.op in OWNER_LEAVES_OPS and author == room.view.current().owner:
            body["beside"] = owner_beside(room, at)
        try:
            body = validate_entry(draft.finish(body) if draft.finish else body)
            return sign_record(key, LOG_KIND, body)
        except (EntryError, RecordError) as error:
            raise EntryRefused(str(error)) from error

    if not draft.precheck:
        return Placement(sign_at(draft.parent or room.view.head))
    if draft.parent is not None:
        return check_rotate(room, sign_at(draft.parent))
    unsigned = Unsigned(author, {**draft.fields, "op": draft.op})
    return place_draft(room, unsigned, sign_at, draft.rules)


def _refuse_held(room: OpenRoom) -> None:
    """Before signing: after a restore our next `seq` may be one we already used."""
    if words := room.held_words():
        raise EntryRefused(words)


def append_draft(
    engine: SyncEngine, room_id: str, key: Ed25519PrivateKey, draft: Draft
) -> tuple[str, tuple[Change, ...]]:
    """Plan `draft` and append it under one room lock; returns its hash and what else it changed.

    Raises:
        EntryRefused: no such room, or the draft is refused (nothing is stored).
    """
    room = engine.rooms.get(room_id)
    if room is None:
        raise EntryRefused(engine.rooms.folder_missing(room_id) or "no such room")
    with room.lock:
        _refuse_held(room)
        planned = plan_entry(room, key, draft)
        try:
            return engine.append_entry(room_id, planned.record.to_json()), planned.changes
        except (ValueError, FolderGone) as error:
            raise EntryRefused(str(error)) from error


def draft_entry(
    room: OpenRoom, key: Ed25519PrivateKey, op: str, fields: Mapping[str, Any], ts: int
) -> SignedRecord:
    """The signed record of `plan_entry`, for a caller that appends it itself.

    Raises:
        EntryRefused: the room is held after a restore, or as `plan_entry`.
    """
    _refuse_held(room)
    return plan_entry(room, key, Draft(op, fields, ts)).record


def sign_and_append(
    engine: SyncEngine,
    identity: LoadedIdentity,
    room_id: str,
    op: str,
    fields: Mapping[str, Any],
    ts: int,
    *,
    precheck: bool = True,
) -> str:
    """`append_draft` with our identity key; returns the entry's hash.

    Raises:
        EntryRefused: no such room, or the draft is refused.
    """
    draft = Draft(op, fields, ts, precheck=precheck)
    return append_draft(engine, room_id, identity.identity_key, draft)[0]

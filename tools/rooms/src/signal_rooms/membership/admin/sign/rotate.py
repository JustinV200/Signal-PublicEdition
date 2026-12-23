"""Rotate the owner's key with the recovery code (spec 7.7 "Stolen owner key").

Part of membership/admin/sign. Runs on the install that holds the recovery code. The entry is
signed by the recovery key (not our identity), builds on `parent` (the last entry the owner
trusts) and names the new owner key: a member's own (a new PC, joined like anyone) or one nobody
has seen, which has no bound device.
"""

from dataclasses import dataclass, field
from typing import Any

from signal_rooms.checks import key_field
from signal_rooms.log.order import LogGraph
from signal_rooms.log.recovery import new_recovery
from signal_rooms.membership.admin.deps import AdminDeps, AdminError, open_room, sign
from signal_rooms.membership.admin.sign.owner import recovery_private_key
from signal_rooms.membership.entry_parent import BEFORE_YOU_TEXT
from signal_rooms.membership.must_follow import stored
from signal_rooms.membership.owner_beside import owner_beside
from signal_rooms.membership.recovery_file import seal_code
from signal_rooms.sync import OpenRoom

PICK_ENTRY_TEXT = "Pick an entry from the room's log."
OLD_PARENT_TEXT = "That entry is from before the last change of owner; pick a later one."
BAD_ITEM_TEXT = "That item isn't one the old owner key made."
PENDING_TEXT = "You haven't joined this room yet."
BAD_KEY_TEXT = "That isn't a usable owner key"
USED_KEY_TEXT = "That key has been in this room before; pick a new one."


@dataclass(frozen=True)
class RotateRequest:
    """What a rotate needs: the typed code, the new owner key, the last trusted entry, and
    optionally the old key's last item to keep (default: the last accepted one we hold)."""

    recovery_code: str = field(repr=False)
    new_key: str
    parent: str
    last_item: str | None = None


def refuse_pending(room: OpenRoom) -> None:
    """AdminError while we are still joining: we may hold none of the old key's items yet, and a
    rotate that names no last item would void every one of them for good."""
    if room.index_status == "pending":
        raise AdminError(PENDING_TEXT)


def old_key_cutoff(
    room: OpenRoom, old_owner: str, last_item: str | None
) -> tuple[int | None, str | None]:
    """(last_aseq, last_item) of the old key: the given item's, else the last one we accept."""
    if last_item is None:
        return room.items.kick_cutoff(room.view, old_owner)
    record = room.items.store.get(last_item) if isinstance(last_item, str) else None
    if record is None or record.author != old_owner:
        raise AdminError(BAD_ITEM_TEXT)
    return record.body["aseq"], last_item


def rotate_fields(
    room: OpenRoom, new_key: str, parent: str, last_item: str | None, commit: dict[str, Any]
) -> dict[str, Any]:
    """A rotate's fields, once its parent and new key pass; the caller holds `room.lock`.
    `commit` is the public half of the next recovery key.

    Raises:
        AdminError: a parent that isn't a placed entry at or after the last owner change, a new
            key that isn't a real key or has been in the room, or a last item the old key
            didn't make.
    """
    state = room.view.current()
    if not room.view.is_placed(parent):
        raise AdminError(PICK_ENTRY_TEXT)
    at_parent = room.view.state_at(parent)
    # The signer refuses these too, but would blame the code. A recovery commit doesn't move the
    # epoch, but a rotate at an older parent would void it.
    if at_parent.owner_epoch != state.owner_epoch or at_parent.recovery_key != state.recovery_key:
        raise AdminError(OLD_PARENT_TEXT)
    # Placed after the owner change isn't enough: someone who hadn't seen it may have signed the
    # parent, and a later entry can then re-order the two and drop the rotate, its code spent.
    if parent not in LogGraph(stored(room)).above(state.owner_epoch) | {state.owner_epoch}:
        raise AdminError(OLD_PARENT_TEXT)
    if problem := key_field()(new_key):
        raise AdminError(f"{BAD_KEY_TEXT}: it {problem}.")
    # Stricter than the rules, which let a former member's key back in. `admitted` keeps everyone
    # who was ever a member.
    if new_key in state.members:
        if new_key == state.owner or new_key not in at_parent.members:
            raise AdminError(BEFORE_YOU_TEXT)
    elif new_key in state.admitted:
        raise AdminError(USED_KEY_TEXT)
    last_aseq, last_item = old_key_cutoff(room, state.owner, last_item)
    return {
        "new_key": new_key,
        "last_aseq": last_aseq,
        "last_item": last_item,
        "recovery_key": commit,
        "beside": owner_beside(room, parent, room.view.position(parent)),
    }


def rotate_owner_key(deps: AdminDeps, room_id: str, request: RotateRequest) -> dict:
    """Move ownership to `request.new_key`; returns `{"entry", "also", "recovery_code",
    "recovery_key"}`. The code is also sealed here until `forget_code` gets its key, so a crash or
    a closed page doesn't lose it.

    Raises:
        AdminError: bad or missing code, a room we haven't joined yet, fields `rotate_fields`
            refuses, or the room's log would drop the rotate. Nothing is stored then, so the
            code stays good.
    """
    key = recovery_private_key(request.recovery_code)
    room = open_room(deps, room_id)
    refuse_pending(room)
    fresh = new_recovery()
    with room.lock:
        fields = rotate_fields(
            room, request.new_key, request.parent, request.last_item, fresh.commit
        )
        entries = len(room.log.hashes())
        path = seal_code(deps.state_dir, room_id, fresh)
        try:
            signed = sign(deps, room_id, "rotate_owner_key", fields, key=key, parent=request.parent)
        except AdminError:  # after any other error the rotate may be stored: keep its only code
            if len(room.log.hashes()) == entries:
                path.unlink(missing_ok=True)
            raise
    return {**signed, "recovery_code": fresh.code, "recovery_key": fresh.commit["public_key"]}

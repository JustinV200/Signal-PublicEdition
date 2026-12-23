"""What an action would do, before it is signed: allowed or not, and the words for the dialog.

Part of membership/admin/read. Nothing is appended: the action's own checks and trial replay run on
a throwaway entry signed with our identity key, so the answer is the one the action would give.
Ops that need the recovery code (rotate, transfer, step-down, the owner's leave) can't be fully
checked until it is typed: their `allowed` is None, or False when they fail for another reason.
"""

from collections.abc import Mapping
from typing import Any

from signal_rooms.identity import fingerprint
from signal_rooms.log.rules import MODE_LEVELS, RoomState, is_owner
from signal_rooms.membership.admin.change_words import MODE_NAMES, change_lines
from signal_rooms.membership.admin.deps import HIGH_POWER_OPS, AdminDeps, AdminError, open_room
from signal_rooms.membership.admin.read.rotate_preview import preview_rotate
from signal_rooms.membership.admin.read.stand_ins import changes_of, with_stand_in_codes
from signal_rooms.membership.admin.sign.leave import leave_fields
from signal_rooms.membership.admin.sign.roles import kick_fields, reinstate_fields
from signal_rooms.membership.admin.sign.room import check_payer
from signal_rooms.membership.entry_signer import Draft, EntryRefused
from signal_rooms.membership.log_copy import copy_log
from signal_rooms.sync import OpenRoom

NEEDS_CODE_OPS = frozenset({"transfer", "step_down"})  # and rotate, and the owner's leave
TEXT_FIELDS = ("member", "to", "mode", "parent", "last_item")  # what this file reads itself
NEEDS_CODE_TEXT = "Checked when you confirm with your recovery code."
TITLES = {
    "kick": "Kick this member?",
    "promote": "Make this member a manager?",
    "demote": "Make this manager a plain member?",
    "transfer": "Hand the room to this member?",
    "rotate_owner_key": "Replace the owner key?",
    "end": "End the room?",
    "mode_change": "Change the room's mode?",
}


def _check_text(fields: Mapping[str, Any]) -> None:
    """AdminError unless each field we read is text or absent (`fields` is any JSON object)."""
    for name in TEXT_FIELDS:
        if not isinstance(fields.get(name), str | None):
            raise AdminError(f"`{name}` must be text.")


def _who(key: str, names: Mapping[str, str]) -> str:
    if name := names.get(key):
        return name
    try:
        return fingerprint(bytes.fromhex(key))
    except (ValueError, TypeError) as error:
        raise AdminError("That isn't a member key.") from error


def _lines(
    op: str, state: RoomState, fields: Mapping[str, Any], names: Mapping[str, str]
) -> list[str]:
    """The plain-words consequences of `op` (the rotate's are in rotate_preview.py)."""
    member = _who(fields.get("member") or fields.get("to") or "00" * 32, names)
    if op == "kick":
        return [f"{member} keeps their old copy but gets nothing new. Their copy can't be wiped."]
    if op == "end":
        return [
            "Members keep their copies. The log keeps syncing so a recovery rotate can undo this."
        ]
    if op == "mode_change":
        mode = fields.get("mode")
        if mode not in MODE_LEVELS:
            return []
        if MODE_LEVELS[mode] > MODE_LEVELS[state.mode]:
            return [f"Members stay at {MODE_NAMES[state.mode]} until they opt in."]
        if state.mode == "full_trust":
            return ["Members keep their local copies; file and skill sync stop."]
        return []
    return {
        "transfer": [f"{member} becomes the owner; you can stay on as a manager."],
        "promote": [f"{member} becomes a manager."],
        "demote": [f"{member} becomes a plain member."],
    }.get(op, [])


def _filled(
    deps: AdminDeps, room: OpenRoom, op: str, fields: Mapping[str, Any]
) -> Mapping[str, Any]:
    """`fields` plus what the action fills in itself, by the same code; the caller holds the lock.

    Raises:
        AdminError: the action would refuse before signing.
    """
    member = str(fields.get("member"))
    if op == "kick":
        return {**fields, **kick_fields(room, member)}
    if op == "reinstate":
        return {**fields, **reinstate_fields(room, member)}
    if op == "leave":
        return {**fields, **leave_fields(room, deps.identity.identity_public_key)}
    if op == "setting" and fields.get("key") == "payer":
        check_payer(deps, room.room_id, fields.get("value"))
    return {"stay_manager": False, **fields} if op in ("transfer", "step_down") else fields


def _verdict(
    deps: AdminDeps,
    room: OpenRoom,
    op: str,
    fields: Mapping[str, Any],
    names: Mapping[str, str],
) -> tuple[bool | None, str | None, list[str]]:
    """(allowed, reason, what else it changes) from a throwaway entry that is never appended."""
    with room.lock:
        own = deps.identity.identity_public_key
        needs_code = op in NEEDS_CODE_OPS or (op == "leave" and is_owner(room.view.current(), own))
        try:
            draft = Draft(op, _filled(deps, room, op, fields), int(deps.clock()))
            drafts = [draft]
            if needs_code:
                drafts = with_stand_in_codes(room, draft)
        except AdminError as refusal:
            return False, str(refusal), []
        copy = copy_log(room)
    try:  # without the lock: the replays can take seconds
        also = change_lines(changes_of(copy, deps.identity.identity_key, drafts), names)
    except EntryRefused as refusal:
        return False, str(refusal), []
    return (None, NEEDS_CODE_TEXT, also) if needs_code else (True, None, also)


def _fingerprint_of(op: str, fields: Mapping[str, Any]) -> str | None:
    """The fingerprint of the member the action is about, for the dialog to show by the name."""
    key = fields.get("to" if op == "transfer" else "member")
    return _who(key, {}) if key else None


def preview(
    deps: AdminDeps,
    room_id: str,
    op: str,
    fields: Mapping[str, Any],
    names: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """The preview of `op` with `fields`.

    Returns `{op, allowed, reason, needs_dialog, title, fingerprint, lines, voids}`; `voids` are
    the entries a rotate undoes (the newest MAX_LIMIT). An action that would change
    anything else needs the dialog too, since that is where its `lines` are read.

    Raises:
        AdminError: no such room, a field that must be text isn't, or (rotate) a room we haven't
            joined yet or a `parent` that isn't a placed log entry.
    """
    _check_text(fields)
    room, names = open_room(deps, room_id), names or {}
    voids: list[dict] = []
    if op == "rotate_owner_key":
        rotate = preview_rotate(deps, room, fields, names)
        lines, voids, reason, also = rotate.lines, rotate.voids, rotate.reason, []
        allowed = None if reason is None else False
        reason = reason or NEEDS_CODE_TEXT
    else:
        with room.lock:
            state = room.view.current()
        lines = _lines(op, state, fields, names)
        allowed, reason, also = _verdict(deps, room, op, fields, names)
    return {
        "op": op,
        "allowed": allowed,
        "reason": reason,
        "needs_dialog": op in HIGH_POWER_OPS or bool(also),
        "title": TITLES.get(op, op.replace("_", " ").capitalize() + "?"),
        "fingerprint": _fingerprint_of(op, fields),
        "lines": lines + also,
        "voids": voids,
    }

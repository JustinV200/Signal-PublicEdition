"""Start joining: pair from a typed code, then register the pending room (D6).

Part of membership/join/joiner. After pairing the joiner writes the create entry into a new room
folder, lists the room as `pending`, writes the join record, counts the inviter's node as paired
on its own host (so it may pull the log from it) and asks for a pull. It stays `pending` (no
files, no posts) until it is joined (progress.py).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_rooms.membership.join.deps import JoinDeps, JoinError, join_lock, refuse_if_member
from signal_rooms.membership.join.joiner.adopt import adopt_request
from signal_rooms.membership.join.joiner.backout import request_standing, settle_withdrawn
from signal_rooms.membership.join.joiner.folders import add_pending_room
from signal_rooms.membership.join.joiner.progress import join_status
from signal_rooms.membership.join.joiner.record import JoinRecord, load_record, save_record
from signal_rooms.pairing import Joiner, JoinOptions, JoinPass, PairingError, join_with_code
from signal_rooms.store import RoomEntry, StoreError, get_room, update_room
from signal_rooms.sync import ROOM_NOT_READY

_CHECKING_VOTE = "We're checking whether they've voted. Try again in a moment."
_REASON_WORDS = {
    "format": "That isn't a code (it looks like ABCDE-FGHJKM).",
    "unreachable": "Couldn't reach the person who made the code. Are they online?",
    "wrong_code": "That code's secret part is wrong.",
    "bad_payload": "The room details didn't check out.",
}


@dataclass(frozen=True)
class Invitation:
    """What a code or an invite gave us: the room, how to reach the inviter, and the pass."""

    room: str
    create: dict[str, Any]
    via: str  # "code" or "invite"
    ref: str  # the code_create or invite entry hash
    inviter_node: str
    inviter_identity: str
    join_pass: JoinPass


def can_ask_again(existing: RoomEntry, old: JoinRecord | None) -> bool:
    """True when a room row is one we left or were removed from, so asking again is allowed."""
    return existing.status == "removed" or bool(old and old.stage == "left")


def is_current_room(state_dir: Path, room_id: str) -> bool:
    """True when we have this room and haven't left it or been removed from it."""
    existing = get_room(state_dir, room_id)
    return existing is not None and not can_ask_again(existing, load_record(state_dir, room_id))


def is_only_reviewing(state_dir: Path, room_id: str) -> bool:
    """True when we are still reading this room's summary: nothing of ours is signed yet."""
    existing = get_room(state_dir, room_id)
    if existing is None or existing.status != "pending":
        return False
    record = load_record(state_dir, room_id)
    return record is not None and record.stage == "summary"


def join_by_code(
    deps: JoinDeps, code_text: str, options: JoinOptions | None = None
) -> dict[str, Any]:
    """Pair with the person who made `code_text` and start joining their room.

    Returns the join status. Blocks while dialling (up to `options.timeout_s` a step).

    Raises:
        JoinError: the code is wrong, nobody answered, or the room can't be set up (in words).
    """
    link = deps.engine.link()
    if link is None:
        raise JoinError("The connection service isn't running.")
    try:
        paired = join_with_code(
            link, Joiner(deps.engine.own_node, deps.own_key), code_text, options or JoinOptions()
        )
    except PairingError as error:
        if error.reason == "refused":
            raise JoinError(f"The code was refused: {error.words or 'no reason given'}") from error
        raise JoinError(_REASON_WORDS[error.reason]) from error
    offer = paired.offer
    return start_join(
        deps,
        Invitation(
            offer.room, offer.create, "code", offer.code_entry, offer.inviter_node,
            offer.inviter_identity, paired.join_pass,
        ),
    )  # fmt: skip


def start_join(deps: JoinDeps, invitation: Invitation) -> dict[str, Any]:
    """Register the room as pending (or refresh the pass of one still at the summary).

    The caller has checked the create entry hashes to `invitation.room`.

    A cancelled request is never revived from here (only `confirm_join` takes it back): while
    members can still vote on it this refuses, and once it is settled we start afresh.

    Raises:
        JoinError: we are already in, or already asked to join, this room, or we cancelled a
            request that is still pending.
    """
    with join_lock(invitation.room):  # the worker's advance waits while we rewrite the record
        return _start(deps, invitation)


def _start(deps: JoinDeps, invitation: Invitation) -> dict[str, Any]:
    now = int(deps.clock())
    record = JoinRecord(
        "summary", invitation.via, invitation.ref, invitation.inviter_node,
        invitation.inviter_identity, invitation.join_pass.ts, invitation.join_pass.sig, now,
    )  # fmt: skip
    try:
        existing = get_room(deps.state_dir, invitation.room)
    except StoreError as error:
        raise JoinError(str(error)) from error
    if existing is None:
        add_pending_room(deps, invitation.room, invitation.create)
    else:
        # A room that isn't open can't be judged, and would sit in `pending`: refuse before its row
        # changes. (After a leave or a kick a new folder wouldn't reuse old numbers, so making a
        # missing one again could be added.)
        rooms = deps.engine.rooms
        if rooms.get(invitation.room) is None:
            raise JoinError(rooms.folder_missing(invitation.room) or ROOM_NOT_READY)
        if existing.status == "pending":
            adopt_request(deps, invitation.room)
        old = load_record(deps.state_dir, invitation.room)
        if can_ask_again(existing, old):
            refuse_if_member(deps, invitation.room)
            if existing.status == "removed":  # declining must put this back, not delete the row
                record = record.with_(earlier_status="removed")
            update_room(deps.state_dir, invitation.room, status="pending")  # asking again
        elif existing.status != "pending" or old is None:
            raise JoinError("You're already in this room.")
        elif old.stage == "withdrawn":
            if request_standing(deps, invitation.room, old) == "pending":
                _ask_for_log(deps, invitation)  # our copy of the log may be behind
                raise JoinError(_CHECKING_VOTE)
            settle_withdrawn(deps, invitation.room)  # admitted: leave; gone: forget
            return _start(deps, invitation)  # the record is no longer withdrawn
        elif old.stage != "summary":
            raise JoinError("You already asked to join this room.")
        else:  # a fresh pass for a room still at the summary keeps what it was before
            record = record.with_(earlier_status=old.earlier_status)
    save_record(deps.state_dir, invitation.room, record)
    deps.engine.rooms.reload()
    _ask_for_log(deps, invitation)
    return join_status(deps, invitation.room)


def _ask_for_log(deps: JoinDeps, invitation: Invitation) -> None:
    """The inviter may now serve us its log; ask for it at once."""
    deps.host.add_paired(invitation.inviter_node, invitation.room)
    deps.engine.pull_soon(invitation.room, invitation.inviter_node)

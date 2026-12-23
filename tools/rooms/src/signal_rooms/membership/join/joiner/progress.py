"""Where a joiner is, in words and in rules (D7): status for the UI, and the worker's advance.

Part of membership/join/joiner. `join_status` only reads (and asks for a pull when the log isn't
here yet). `advance` is the same judgement, but it also keeps what has become final: denied,
refused, confirm_again, joined (which flips the room to `member` in rooms.json). Joined needs
three things: our key is a member in the replayed log; either only the inviter had to vote or we
pulled from a member other than the inviter after we asked; and nobody who joined before us is
missing from the summary we confirmed (else the joiner looks again: confirm_again).
"""

import logging
from dataclasses import dataclass, field
from typing import Any

from signal_rooms.log.rules import RoomState
from signal_rooms.log.rules.state import (
    CLOSED_BY_MEMBERSHIP,
    CLOSED_BY_REQUEST,
    STATUS_ADMITTED,
    STATUS_DENIED,
    STATUS_PENDING,
    JoinRequest,
)
from signal_rooms.membership.join.deps import JoinDeps, JoinError, join_lock, open_room
from signal_rooms.membership.join.joiner.backout import settle_withdrawn
from signal_rooms.membership.join.joiner.record import JoinRecord, load_record, save_record
from signal_rooms.membership.join.summary import person_maker, room_name
from signal_rooms.store import StoreError, get_room, load_rooms, update_room
from signal_rooms.sync import OpenRoom

log = logging.getLogger(__name__)

# Stages `advance` keeps once reached; "syncing" is only ever derived from `requested`.
_FINAL_BY_RULES = ("denied", "refused", "confirm_again", "joined")
# Why the rules (log/rules/requests.py), rather than a member's no, ended our request.
_CLOSED_TEXTS = {
    CLOSED_BY_REQUEST: "A newer request from you replaced this one.",
    CLOSED_BY_MEMBERSHIP: (
        "You became a member of this room without this request, so it was closed. Cancel it to "
        "clear it."
    ),
}
_TEXTS = {
    "summary": "Review the room, then confirm to join.",
    "syncing": "Waiting to sync from another member",
    "denied": "A member said no to your request.",
    "refused": "Your request didn't go through.",
    "confirm_again": "People joined before you. Look at the room again.",
    "joined": "You're in.",
    "left": "You left this room.",
    "removed": "You were removed from this room.",
    "ended": "This room has ended.",
    "withdrawn": (
        "Your request is still waiting on members' votes; you'll leave automatically if it's "
        "approved. Confirm again to stay in the queue."
    ),
}


_NOT_STARTED = "You haven't started joining this room."


@dataclass
class Evaluation:
    """The judged stage, plus what the status shows with it."""

    stage: str
    log_ready: bool = False
    approved: list[str] = field(default_factory=list)
    waiting_on: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    voters: int = 0
    text: str | None = None  # overrides the stage's usual words


def _log_ready(deps: JoinDeps, record: JoinRecord, room_id: str) -> bool:
    """Whether we pulled the log from the inviter since pairing."""
    last = deps.engine.last_pull_ok(room_id, record.inviter_node)
    return last is not None and last >= record.paired_at


def _unknown_members(state: RoomState, record: JoinRecord, own: str) -> list[str]:
    """Members admitted before us whom the summary we confirmed didn't show."""
    ours = state.members.get(own)
    shown = set(record.summary_members)
    return [k for k, standing in state.members.items() if k != own and k not in shown and (
        ours is None or standing < ours
    )]  # fmt: skip


def _other_member_nodes(deps: JoinDeps, state: RoomState, record: JoinRecord) -> set[str]:
    """Bound devices of members other than us whose node isn't the inviter's."""
    nodes = {state.endpoints.get(k) for k in state.members if k != deps.own_key}
    return {n for n in nodes if n and n not in (record.inviter_node, deps.engine.own_node)}


def _evaluate_request(deps: JoinDeps, room: OpenRoom, record: JoinRecord) -> Evaluation:
    """Judge a stage that is still moving: requested, syncing, or one the rules ended."""
    own = deps.own_key
    with room.lock:
        state = room.view.current()
    request = state.requests.get(record.request or "")
    if request is None:  # the rules refuse a join by someone who is already in (a reinstate)
        is_in = own in state.members
        return Evaluation("refused", text=_CLOSED_TEXTS[CLOSED_BY_MEMBERSHIP] if is_in else None)
    base = {
        "approved": sorted(request.approvals),
        "waiting_on": sorted(request.voters - request.approvals),
        "voters": len(request.voters),
    }
    if request.status == STATUS_DENIED:
        return Evaluation("denied", text=_CLOSED_TEXTS.get(request.closed_by or ""), **base)
    if own not in state.members:
        if request.status == STATUS_PENDING:
            return Evaluation("requested", **base)
        was_kicked = request.status == STATUS_ADMITTED and own in state.cutoffs
        return Evaluation("refused", text=_TEXTS["removed"] if was_kicked else None, **base)
    unknown = _unknown_members(state, record, own)
    if unknown:
        return Evaluation("confirm_again", unknown=unknown, **base)
    since = record.requested_at or 0
    pulled = any(
        (deps.engine.last_pull_ok(room.room_id, node) or 0) >= since
        for node in _other_member_nodes(deps, state, record)
    )
    only_inviter = request.voters == {record.inviter_identity}
    done = only_inviter or pulled or _only_owner_missing(deps, room.room_id, state, record, request)
    return Evaluation("joined" if done else "syncing", **base)


def _only_owner_missing(
    deps: JoinDeps, room_id: str, state: RoomState, record: JoinRecord, request: JoinRequest
) -> bool:
    """Whether we were let in without everyone's yes, we pulled from the inviter since we asked,
    and only the owner's PC could vouch for the log besides. An owner back on a new PC would
    otherwise wait for their lost one forever."""
    others = _other_member_nodes(deps, state, record)
    pulled = deps.engine.last_pull_ok(room_id, record.inviter_node) or 0
    return (
        bool(request.voters - request.approvals)
        and pulled >= (record.requested_at or 0)
        and others <= {state.endpoints.get(state.owner)}
    )


def _standing_now(deps: JoinDeps, room: OpenRoom) -> Evaluation:
    """Where we stand in a room we joined. Only read, never kept: the record stays `joined`."""
    with room.lock:
        state = room.view.current()
        cutoff = state.cutoffs.get(deps.own_key)
        last = room.log.get(cutoff.entry) if cutoff else None
    if state.ended:
        return Evaluation("ended", True)
    if deps.own_key in state.members:
        if state.endpoints.get(deps.own_key) == deps.engine.own_node:
            return Evaluation("joined", True)
        return Evaluation("removed", True, text="You're in this room on another device now.")
    has_left = last is not None and last.body["op"] == "leave"
    return Evaluation("left" if has_left else "removed", True)


def evaluate(deps: JoinDeps, room: OpenRoom, record: JoinRecord) -> Evaluation:
    """Judge the record against the log now (reads only)."""
    ready = _log_ready(deps, record, room.room_id)
    if record.stage == "summary":
        return Evaluation("summary", ready)
    if record.stage == "confirm_again":
        with room.lock:
            state = room.view.current()
        if deps.own_key not in state.members and deps.own_key in state.cutoffs:  # kicked since
            return Evaluation("refused", True, text=_TEXTS["removed"])
        return Evaluation(
            "confirm_again", True, unknown=_unknown_members(state, record, deps.own_key)
        )
    if record.stage in ("denied", "refused"):  # re-judge so the special wordings survive
        again = _evaluate_request(deps, room, record)
        return again if again.stage == record.stage else Evaluation(record.stage, True)
    if record.stage == "joined":
        return _standing_now(deps, room)
    if record.stage in ("withdrawn", "left"):
        return Evaluation(record.stage, True)
    result = _evaluate_request(deps, room, record)
    result.log_ready = True
    return result


def _status(deps: JoinDeps, room: OpenRoom, evaluation: Evaluation) -> dict[str, Any]:
    """The `join_status` dict for an evaluation."""
    who = person_maker(deps, room)
    stage = evaluation.stage
    votes = None
    if evaluation.voters:
        waiting = len(evaluation.waiting_on)
        votes = {
            "approved": [who(k) for k in evaluation.approved],
            "waiting_on": [who(k) for k in evaluation.waiting_on],
            "text": f"Waiting for {waiting} of {evaluation.voters} votes",
        }
    text = evaluation.text or _TEXTS.get(stage) or (votes or {}).get("text", "Waiting for votes")
    if stage == "summary" and not evaluation.log_ready:
        text = "Getting the room's details..."
    return {
        "room": room.room_id,
        "name": room_name(room),
        "stage": stage,
        "log_ready": evaluation.log_ready,
        "votes": votes if stage in ("requested", "syncing") else None,
        "unknown_members": [who(k) for k in evaluation.unknown],
        "text": text,
    }


def _record_for(deps: JoinDeps, room_id: str) -> JoinRecord:
    record = load_record(deps.state_dir, room_id)
    if record is None:
        raise JoinError(_NOT_STARTED)
    return record


def join_status(deps: JoinDeps, room_id: str) -> dict[str, Any]:
    """Where we are in joining the room (read-only apart from asking for a pull).

    Raises:
        JoinError: we aren't joining this room, or it is gone from this PC.
    """
    if deps.engine.rooms.get(room_id) is None:
        raise JoinError(_NOT_STARTED)
    room = open_room(deps, room_id)
    record = _record_for(deps, room_id)
    evaluation = evaluate(deps, room, record)
    if not evaluation.log_ready:
        deps.engine.pull_soon(room_id, record.inviter_node)
    return _status(deps, room, evaluation)


def advance(deps: JoinDeps, room_id: str) -> dict[str, Any]:
    """`join_status`, plus keeping what became final; a joined room turns `member` here."""
    with join_lock(room_id):
        return _advance(deps, room_id)


def _advance(deps: JoinDeps, room_id: str) -> dict[str, Any]:
    room = open_room(deps, room_id)
    record = _record_for(deps, room_id)
    evaluation = evaluate(deps, room, record)
    if evaluation.stage in _FINAL_BY_RULES and evaluation.stage != record.stage:
        record = record.with_(stage=evaluation.stage)
        save_record(deps.state_dir, room_id, record)
    elif evaluation.stage == "syncing":
        with room.lock:
            state = room.view.current()
        for node in _other_member_nodes(deps, state, record):
            deps.engine.pull_soon(room_id, node)
    elif not evaluation.log_ready:
        deps.engine.pull_soon(room_id, record.inviter_node)
    if record.stage == "joined":
        _ensure_member(deps, room_id)
    return _status(deps, room, evaluation)


def _ensure_member(deps: JoinDeps, room_id: str) -> None:
    """Flip a joined room's index row to `member`; retried on every advance if a write failed."""
    try:
        entry = get_room(deps.state_dir, room_id)
        if entry is not None and entry.status == "pending":
            update_room(deps.state_dir, room_id, status="member")
            deps.engine.rooms.reload()
    except (StoreError, OSError) as error:
        raise JoinError(str(error)) from error


def advance_all(deps: JoinDeps) -> None:
    """Advance every pending room that has a join record; one bad room never stops the rest."""
    try:
        entries = load_rooms(deps.state_dir)
    except (OSError, StoreError) as error:
        log.warning("join: can't read the rooms index: %s", error)
        return
    for entry in entries:
        if entry.status != "pending":
            continue
        try:
            with join_lock(entry.room_id):  # the record we read is the one we act on
                record = load_record(deps.state_dir, entry.room_id)
                if record is not None and record.stage == "withdrawn":
                    settle_withdrawn(deps, entry.room_id)
                elif record is not None:
                    advance(deps, entry.room_id)
        except Exception:  # one bad room must not stop the others
            log.exception("join: room %s failed to advance", entry.room_id)

"""Back out of a join the joiner reconsidered: forget it, leave it, or withdraw a pending request.

Part of membership/join/joiner. What the replayed log says of OUR OWN request decides (backout.py
does the work): admitted -> a signed `leave` (as the spec says "if the joiner declines, they
leave"); still pending -> keep the room, not a member, at stage `withdrawn` until the request is
settled (else a vote could admit a ghost this device can't leave); nothing or denied -> forget the
room, its record and its folder (only `log/`, never anything the person added).
"""

from typing import Any

from signal_rooms.membership.join.deps import JoinDeps, JoinError, join_lock, open_room
from signal_rooms.membership.join.joiner.adopt import adopt_request
from signal_rooms.membership.join.joiner.backout import (
    forget_room,
    leave_room,
    request_standing,
    settle_withdrawn,
    withdraw_request,
)
from signal_rooms.membership.join.joiner.progress import advance
from signal_rooms.membership.join.joiner.record import load_record


def decline_join(deps: JoinDeps, room_id: str) -> dict[str, Any]:
    """Drop the join; returns `{"declined": "forgotten" | "left" | "withdrawn"}`.

    Raises:
        JoinError: we aren't joining this room, or already joined it (use leave).
    """
    open_room(deps, room_id)
    with join_lock(room_id):  # judge and write together; the worker's advance waits
        return _decline(deps, room_id)


def _decline(deps: JoinDeps, room_id: str) -> dict[str, Any]:
    adopt_request(deps, room_id)
    advance(deps, room_id)  # settle the stage first
    record = load_record(deps.state_dir, room_id)
    if record is None:
        raise JoinError("You haven't started joining this room.")
    if record.stage == "joined":
        raise JoinError("You're already in this room; leave it instead.")
    if record.stage == "left":
        raise JoinError("You already left this room.")
    if record.stage == "withdrawn":
        return settle_withdrawn(deps, room_id)
    standing = request_standing(deps, room_id, record)
    if standing == "admitted":
        return leave_room(deps, room_id, record)
    if standing == "pending":
        return withdraw_request(deps, room_id, record)
    return forget_room(deps, room_id, record)

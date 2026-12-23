"""Kick, reinstate, promote, demote, grants and manager powers.

Part of membership/admin/sign. Each action signs one entry; the rules decide who may.
"""

from typing import Any

from signal_rooms.log.rules.state import STATUS_PENDING
from signal_rooms.membership.admin.deps import AdminDeps, AdminError, open_room, sign
from signal_rooms.sync import OpenRoom, PeerKind

ASKING_TEXT = "They have asked to join again; vote on their request instead."
NO_DEVICE_TEXT = "Can't find the device they used; ask them to join again with a code."


def kick_fields(room: OpenRoom, member: str) -> dict[str, Any]:
    """A kick's fields, recording the last item of `member` we hold as the content cut-off. The
    caller holds `room.lock` until it signs, so the cut-off is the one it signs against."""
    last_aseq, last_item = room.items.kick_cutoff(room.view, member)
    return {"member": member, "last_aseq": last_aseq, "last_item": last_item}


def reinstate_fields(room: OpenRoom, member: str) -> dict[str, Any]:
    """A reinstate's fields: `member` on the device they had before the kick.

    Raises:
        AdminError: no kicked device of theirs is known (or they have asked to join again).
    """
    kicked = (p for p in room.peers.values() if p.kind is PeerKind.KICKED and p.key == member)
    peer = next(kicked, None)
    if peer is None:
        requests = room.view.current().requests.values()
        is_asking = any(r.joiner == member and r.status == STATUS_PENDING for r in requests)
        raise AdminError(ASKING_TEXT if is_asking else NO_DEVICE_TEXT)
    return {"member": member, "endpoint": peer.node}


def kick(deps: AdminDeps, room_id: str, member: str) -> dict:
    """Kick `member`: they keep their old copy but get nothing new."""
    room = open_room(deps, room_id)
    with room.lock:
        return sign(deps, room_id, "kick", kick_fields(room, member))


def reinstate(deps: AdminDeps, room_id: str, member: str) -> dict:
    """Reinstate a kicked `member` on the device they had before the kick."""
    room = open_room(deps, room_id)
    with room.lock:
        return sign(deps, room_id, "reinstate", reinstate_fields(room, member))


def promote(deps: AdminDeps, room_id: str, member: str) -> dict:
    """Make a plain member a manager."""
    return sign(deps, room_id, "promote", {"member": member})


def demote(deps: AdminDeps, room_id: str, member: str) -> dict:
    """Make a manager a plain member."""
    return sign(deps, room_id, "demote", {"member": member})


def set_grant(deps: AdminDeps, room_id: str, member: str, grant: str, on: bool) -> dict:
    """Give a plain member `grant` (on) or take it away (off)."""
    op = "grant" if on else "revoke"
    return sign(deps, room_id, op, {"member": member, "grant": grant})


def set_powers(deps: AdminDeps, room_id: str, member: str, powers: list[str]) -> dict:
    """Set the full list of a manager's powers."""
    return sign(deps, room_id, "manager_powers", {"member": member, "powers": powers})

"""Keeps each room's index status and name in step with its log.

Part of membership/admin. The status in `rooms.json` is a cache of the log's verdict on us:
`ended`, `member` (our key is a member and its bound device is this node) or `removed`. Rooms
that are `pending` belong to the join flow and are never touched.
"""

import logging

from signal_rooms.membership.admin.deps import AdminDeps
from signal_rooms.membership.admin.recovery_code import commit_if_new_owner
from signal_rooms.store import StoreError, load_rooms, update_room
from signal_rooms.sync import OpenRoom

log = logging.getLogger(__name__)


def target_status(room: OpenRoom, own_node: str) -> str | None:
    """The index status the log gives us in `room`: ended, member or removed.

    None while no stored entry is by our key: a member whose log hasn't caught up looks the
    same, so the status is left alone. Once the log holds an entry of ours that doesn't make us a
    member (a dropped join, a voided admission, a kick, a leave), we are `removed`.
    """
    with room.lock:
        state = room.view.current()
        if state.ended:
            return "ended"
        key = room.own_key
        if key not in state.members:
            return "removed" if _has_entry_by(room, key) else None
        return "member" if state.endpoints.get(key) == own_node else "removed"


def _has_entry_by(room: OpenRoom, key: str) -> bool:
    """Whether any stored log entry (placed or not) is authored by `key`."""
    records = (room.log.get(h) for h in room.log.hashes())
    return any(record is not None and record.author == key for record in records)


def _reconcile_room(deps: AdminDeps, room_id: str, status: str, name: str) -> bool:
    """Bring one room's index row in line with its log; True if the row changed."""
    room = deps.engine.rooms.get(room_id)
    if room is None or room.view.room_id is None:
        return False  # not loaded, or the log has no create yet
    try:
        commit_if_new_owner(deps, room)
    except Exception:  # a failed commit must not stop the status and name update
        log.exception("admin: recovery commit failed for room %s", room_id)
    with room.lock:
        wanted = {
            "status": target_status(room, deps.engine.own_node) or status,
            "name": room.view.current().settings.get("name", name),
        }
    current = {"status": status, "name": name}
    changes = {key: value for key, value in wanted.items() if value != current[key]}
    if changes:
        update_room(deps.state_dir, room_id, **changes)
    return bool(changes)


def reconcile_all(deps: AdminDeps) -> list[str]:
    """Reconcile every room that isn't pending; returns the ids of the rooms that changed.

    One bad room never stops the rest. The engine reloads once if anything changed.
    """
    try:
        rooms = load_rooms(deps.state_dir, dms=True)
    except (OSError, StoreError) as error:
        log.warning("admin: can't read the rooms index: %s", error)
        return []
    changed: list[str] = []
    for entry in rooms:
        if entry.status == "pending":
            continue
        try:
            if _reconcile_room(deps, entry.room_id, entry.status, entry.name):
                changed.append(entry.room_id)
        except Exception:  # one bad room must not stop the others
            log.exception("admin: room %s failed", entry.room_id)
    if changed:
        deps.engine.rooms.reload()
    return changed

"""The three ways out of a join: leave the room, forget it, or settle a withdrawn request.

Part of membership/join/joiner. `decline.py` picks the way; the worker's `advance_all` settles a
`withdrawn` record here once the log shows what became of our request (nothing here calls
progress.py, so both can use it).
"""

from pathlib import Path
from typing import Any

from signal_rooms.log.rules.state import STATUS_ADMITTED, STATUS_PENDING
from signal_rooms.membership.entry_signer import EntryRefused, sign_and_append
from signal_rooms.membership.join.deps import JoinDeps, JoinError, join_lock, open_room
from signal_rooms.membership.join.joiner.folders import remove_pending_folder
from signal_rooms.membership.join.joiner.record import (
    JoinRecord,
    delete_record,
    load_record,
    save_record,
)
from signal_rooms.store import StoreError, get_room, remove_room, update_room


def request_standing(deps: JoinDeps, room_id: str, record: JoinRecord) -> str:
    """What the log says of our own request: "admitted" (and we are a member), "pending" or "gone".

    "gone" covers no request, a denied or dropped one, and one that was admitted without
    counting us in (the rules voided it).
    """
    room = open_room(deps, room_id)
    with room.lock:
        state = room.view.current()
    ours = state.requests.get(record.request or "")
    if ours is None or ours.joiner != deps.own_key:
        return "gone"
    if ours.status == STATUS_ADMITTED:
        return "admitted" if deps.own_key in state.members else "gone"
    return "pending" if ours.status == STATUS_PENDING else "gone"


def leave_room(deps: JoinDeps, room_id: str, record: JoinRecord) -> dict[str, Any]:
    """Sign our `leave` (we never posted, D8, so no cut-off) and mark the room `removed`."""
    try:
        sign_and_append(
            deps.engine, deps.identity, room_id, "leave",
            {"last_aseq": None, "last_item": None}, int(deps.clock()),
        )  # fmt: skip
        update_room(deps.state_dir, room_id, status="removed")
    except (EntryRefused, StoreError) as error:
        raise JoinError(str(error)) from error
    save_record(deps.state_dir, room_id, record.with_(stage="left"))
    deps.engine.rooms.reload()
    return {"declined": "left"}


def forget_room(deps: JoinDeps, room_id: str, record: JoinRecord) -> dict[str, Any]:
    """Remove the room from rooms.json, its record, and its folder when it is only `log/`.

    A room we were `removed` from before pairing again keeps its row (back to `removed`) and its
    folder: it was ours before this join started. A room the log has us in on this device (a
    reinstate let us in) becomes an ordinary room of ours; only the join is forgotten.
    """
    room = open_room(deps, room_id)
    with room.lock:
        state = room.view.current()
    is_member_here = (
        deps.own_key in state.members and state.endpoints.get(deps.own_key) == deps.engine.own_node
    )
    kept = record.earlier_status or ("member" if is_member_here else None)
    try:
        if kept is not None:
            update_room(deps.state_dir, room_id, status=kept)
            delete_record(deps.state_dir, room_id)
            deps.engine.rooms.reload()
            return {"declined": "forgotten"}
        entry = get_room(deps.state_dir, room_id)
        remove_room(deps.state_dir, room_id)
    except StoreError as error:
        raise JoinError(str(error)) from error
    delete_record(deps.state_dir, room_id)
    deps.engine.rooms.reload()  # closes the room's files before its folder is deleted
    if entry is not None:
        remove_pending_folder(Path(entry.folder), deps.rooms_home)
    return {"declined": "forgotten"}


def withdraw_request(deps: JoinDeps, room_id: str, record: JoinRecord) -> dict[str, Any]:
    """Keep the room (still not a member) until our pending request is settled in the log."""
    save_record(deps.state_dir, room_id, record.with_(stage="withdrawn"))
    return {"declined": "withdrawn"}


def settle_withdrawn(deps: JoinDeps, room_id: str) -> dict[str, Any]:
    """Act on a withdrawn request: admitted -> leave, denied or dropped -> forget, else wait.

    Reads the record under the join lock, so it does nothing if the record moved on meanwhile.
    """
    with join_lock(room_id):
        record = load_record(deps.state_dir, room_id)
        if record is None or record.stage != "withdrawn":
            return {"declined": "withdrawn"}
        standing = request_standing(deps, room_id, record)
        if standing == "admitted":
            return leave_room(deps, room_id, record)
        if standing == "gone":
            return forget_room(deps, room_id, record)
        return {"declined": "withdrawn"}

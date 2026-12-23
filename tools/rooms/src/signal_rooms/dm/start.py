"""Start a direct message, or accept one that was sent to us.

Part of dm/. Starting signs a `create` naming the other person; accepting signs a `dm_join` in
theirs. Both are a person's click. The card travels by rpc in a room we share.
"""

import logging
import threading
from typing import Any

from signal_rooms.dm.cards import CARD_METHOD, is_cancelled, verify_dm
from signal_rooms.dm.known import OPEN, WAITING, current, load_dms
from signal_rooms.dm.requests import drop_request, load_requests
from signal_rooms.log import LOG_KIND, EntryHeader, LogStoreError, make_entry_body
from signal_rooms.log.recovery import new_recovery
from signal_rooms.membership import EntryRefused, sign_and_append
from signal_rooms.membership.join import (
    JoinDeps,
    JoinError,
    call_rpc,
    open_room,
    own_name,
    shared_people,
    store_room,
)
from signal_rooms.signing import RecordError, sign_record
from signal_rooms.store import RoomEntry, StoreError, counts_as_blocked, get_room
from signal_rooms.sync import PeerKind, Sender

log = logging.getLogger(__name__)

DM_NAME = "Direct message"
DM_LOCK = threading.RLock()  # the routes and the worker must not start or accept one twice
# Under the state folder, which managed agents can't reach. A short name from the room id keeps the
# log's paths inside Windows' limit; the index stores the whole folder.
_FOLDER = "dm"
_FOLDER_ID_CHARS = 16
_CARD_WAIT_S = 3.0
_BLOCKED = "You blocked this person. Unblock them first."
_STRANGER = "You can only message people you share a room with."
_CANCELLED = "They cancelled this request."


def open_dm(deps: JoinDeps, member: str) -> dict[str, Any]:
    """The direct message with `member`: the one we have, else accept theirs, else start one.

    Returns:
        `{"room", "state"}`.

    Raises:
        JoinError: ourselves, a blocked person, someone we share no room with, or a failed write.
    """
    if member == deps.own_key:
        raise JoinError("You can't message yourself.")
    if counts_as_blocked(deps.state_dir, member):
        raise JoinError(_BLOCKED)
    person = shared_people(deps, {deps.own_key}).get(member)
    if person is None:
        raise JoinError(_STRANGER)
    with DM_LOCK:
        dm = current(load_dms(deps, member))
        if dm and (dm.status == OPEN or (dm.status == WAITING and dm.ours)):
            return {"room": dm.entry.room_id, "state": dm.status}
        requests = load_requests(deps.state_dir, deps.clock())
        request = next((r for r in requests if r["author"] == member), None)
        if not request:
            room_id = _create(deps, member, person["node"])
    if request:
        return accept(deps, request)  # outside the lock: it may first wait for their answer
    _send_without_waiting(deps, room_id, person)
    return {"room": room_id, "state": WAITING}


def _send_without_waiting(deps: JoinDeps, room_id: str, person: dict[str, Any]) -> None:
    """`send_card` for a click: an offline person holds a send for 10 s, which is all the console
    waits for its reply, so wait a little and let a slow send finish on its own."""
    sending = threading.Thread(target=send_card, args=(deps, room_id, person), daemon=True)
    sending.start()
    sending.join(_CARD_WAIT_S)


def send_card(deps: JoinDeps, room_id: str, person: dict[str, Any]) -> None:
    """Send a waiting direct message's card to `person` (a `shared_people` row). Best effort:
    the worker sends it again until they join."""
    record = open_room(deps, room_id).log.get(room_id)
    args = {"create": record.to_json()}
    try:
        call_rpc(deps, person["node"], person["via_room"], CARD_METHOD, args)
    except JoinError as error:
        log.info("dm: card not delivered: %s", error)


def accept(deps: JoinDeps, request: dict[str, Any]) -> dict[str, Any]:
    """Join the direct message a request offers. Safe to run again after a crash.

    Returns:
        `{"room", "state"}`.

    Raises:
        JoinError: blocked, cancelled, the card doesn't check out, or it couldn't be stored or
            signed.
    """
    author = request["author"]
    if counts_as_blocked(deps.state_dir, author):
        raise JoinError(_BLOCKED)
    if is_cancelled(deps, request):
        drop_request(deps.state_dir, request["room"], deps.clock())
        raise JoinError(_CANCELLED)
    with DM_LOCK:
        sender = Sender(request["node"], author, PeerKind.MEMBER, None)
        record = verify_dm(request["create"], deps.own_key, deps.engine.own_node, sender)
        if get_room(deps.state_dir, record.hash) is None:
            _store(deps, record.hash, request["create"], author)
        room = open_room(deps, record.hash)
        with room.lock:
            state = room.view.current()
        if not state.ended and deps.own_key not in state.admitted:
            _sign_join(deps, record.hash)
        drop_request(deps.state_dir, record.hash, deps.clock())
        if state.ended:
            raise JoinError(_CANCELLED)
    return {"room": record.hash, "state": OPEN}


def _sign_join(deps: JoinDeps, room_id: str) -> None:
    fields = {"endpoint": deps.engine.own_node, "name": own_name(deps)}
    now = int(deps.clock())
    try:
        sign_and_append(deps.engine, deps.identity, room_id, "dm_join", fields, now)
    except EntryRefused as error:
        raise JoinError(f"Couldn't accept it: {error}") from error


def _create(deps: JoinDeps, member: str, node: str) -> str:
    """Sign and store a new direct message's create entry; returns its room id."""
    now = int(deps.clock())
    fields = {
        "name": DM_NAME,
        "mode": "chat_only",
        # The code is dropped here on purpose: nobody may ever take a direct message over.
        "recovery_key": new_recovery().commit,
        "endpoint": deps.engine.own_node,
        "owner_name": own_name(deps),
        "dm_with": member,
        "dm_node": node,
    }
    try:
        body = make_entry_body("create", EntryHeader(None, None, 1, now), fields)
        record = sign_record(deps.identity.identity_key, LOG_KIND, body)
    except (RecordError, ValueError) as error:
        raise JoinError(f"Couldn't start it: {error}") from error
    _store(deps, record.hash, record.to_json(), member)
    return record.hash


def _store(deps: JoinDeps, room_id: str, create: dict, partner: str) -> None:
    folder = deps.state_dir / _FOLDER / room_id[:_FOLDER_ID_CHARS]
    now = int(deps.clock())
    entry = RoomEntry(room_id, DM_NAME, str(folder), "member", now, dm=partner)
    try:
        store_room(deps.state_dir, create, entry)
    except (LogStoreError, StoreError, OSError, ValueError) as error:
        raise JoinError(f"Couldn't save the direct message: {error}") from error
    deps.engine.rooms.reload()

"""The `dm_card` rpc: how a direct message's create entry reaches the person it names, and
`dm_cancelled`: how they learn that its author cancelled it.

Part of dm/. Both go through a room both are in, so the link says who is talking. Receiving a card
only stores a request: nothing is ever signed here.
"""

import logging
import threading
from collections.abc import Callable
from typing import Any

from signal_rooms.checks import any_object, check_object, hex_field
from signal_rooms.dm.requests import save_request
from signal_rooms.log import LOG_KIND, EntryError, VerifiedRecord, validate_entry
from signal_rooms.membership.join import JoinDeps, JoinError, call_rpc
from signal_rooms.signing import RecordError, verify_record
from signal_rooms.store import counts_as_blocked, get_room
from signal_rooms.sync import Sender

log = logging.getLogger(__name__)
CARD_METHOD = "dm_card"
_CANCELLED_METHOD = "dm_cancelled"
# The console waits about 10 s for an accept, and a send to an offline person takes that long.
_ASK_WAIT_S = 3.0
_NOT_A_CARD = "That isn't a direct message for you."


def verify_dm(create: object, own_key: str, own_node: str, sender: Sender) -> VerifiedRecord:
    """The signed `create` of a direct message from `sender` to this install.

    Raises:
        JoinError: not a valid create, not naming us and our device, or not the sender's own.
    """
    try:
        record = verify_record(create, kind=LOG_KIND)
        body = validate_entry(record.body)
    except (RecordError, EntryError) as error:
        raise JoinError(_NOT_A_CARD) from error
    for_us = (
        body["op"] == "create"
        and body.get("dm_with") == own_key
        and body.get("dm_node") == own_node
    )
    if not for_us or record.author != sender.key or body["endpoint"] != sender.node:
        raise JoinError(_NOT_A_CARD)
    return record


def _receive(deps: JoinDeps, args: dict[str, Any], sender: Sender) -> dict[str, Any]:
    """Store the request. The answer is `{}` whether or not it was kept, so a blocked sender
    isn't told."""
    data = check_object(args, {"create": any_object()}, what="card")
    record = verify_dm(data["create"], deps.own_key, deps.engine.own_node, sender)
    blocked = counts_as_blocked(deps.state_dir, record.author)
    if not blocked and get_room(deps.state_dir, record.hash) is None:
        request = {
            "room": record.hash,
            "create": data["create"],
            "author": record.author,
            "node": sender.node,
            "via_room": sender.room_id,
            "at": int(deps.clock()),
        }
        save_request(deps.state_dir, request)
    return {}


def is_cancelled(deps: JoinDeps, request: dict[str, Any]) -> bool:
    """Whether the request's author says they ended it. Only their node is asked, so nobody else
    can withdraw a card. False too when they don't answer in time."""
    answers: list[bool] = []

    def ask() -> None:
        node, via, args = request["node"], request["via_room"], {"room": request["room"]}
        try:
            answers.append(call_rpc(deps, node, via, _CANCELLED_METHOD, args)["cancelled"] is True)
        except (JoinError, KeyError, TypeError) as error:
            log.info("dm: can't ask about a request: %s", error)

    asking = threading.Thread(target=ask, daemon=True)
    asking.start()
    asking.join(_ASK_WAIT_S)
    return answers == [True]


def _answer_cancelled(deps: JoinDeps, args: dict[str, Any], sender: Sender) -> dict[str, Any]:
    """True only for a direct message with the sender that has ended; they learn no other."""
    data = check_object(args, {"room": hex_field(64)}, what="card")
    room = deps.engine.rooms.get(data["room"])
    if room is None or not room.dm:
        return {"cancelled": False}
    with room.lock:
        state = room.view.current()
    return {"cancelled": state.ended and state.dm is not None and state.dm.partner == sender.key}


def register_dm_rpc(deps_for: Callable[[], JoinDeps], register: Callable[..., None]) -> None:
    """Answer `dm_card` and `dm_cancelled`; `register` is `SyncEngine.register_rpc`."""
    register(CARD_METHOD, lambda args, sender: _receive(deps_for(), args, sender))
    register(_CANCELLED_METHOD, lambda args, sender: _answer_cancelled(deps_for(), args, sender))

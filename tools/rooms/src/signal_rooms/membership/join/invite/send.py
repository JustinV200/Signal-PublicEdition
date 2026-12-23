"""Invite a person by name: sign the invite, keep its pass key, send them a card.

Part of membership/join/invite. Nothing adds the invitee: they must accept the card, and then the
members vote like for any join. The pass key stays in memory (D1, D4); the card goes by rpc in
the room we share with them, so it needs them online (otherwise `delivered` is False and the
inviter may invite again).
"""

import logging
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from signal_rooms.membership.entry_signer import EntryRefused, sign_and_append
from signal_rooms.membership.join.deps import JoinDeps, JoinError, open_room
from signal_rooms.membership.join.invite.keys import InviteKey, InviteKeys
from signal_rooms.membership.join.invite.people import invite_people
from signal_rooms.membership.join.invite.rpc_call import CARD_METHOD, call_rpc
from signal_rooms.membership.join.summary import room_name

log = logging.getLogger(__name__)
INVITE_LIFETIME_S = 86400
_NAME_FALLBACK = "Someone"  # the invite entry needs a name; the invitee names themselves later


def invite_person(deps: JoinDeps, keys: InviteKeys, room_id: str, invitee: str) -> dict[str, Any]:
    """Invite `invitee` (a key from `invite_people`) to the room.

    Returns:
        `{"invite": entry hash, "delivered": bool}`.

    Raises:
        JoinError: the person isn't someone we share a room with, or the rules refuse the invite.
    """
    person = next((p for p in invite_people(deps, room_id) if p["key"] == invitee), None)
    if person is None:
        raise JoinError("You can only invite people you share another room with.")
    pass_key = Ed25519PrivateKey.generate()
    now = int(deps.clock())
    expires = now + INVITE_LIFETIME_S
    fields = {
        "invitee": invitee,
        "name": person["name"] or _NAME_FALLBACK,
        "expires": expires,
        "pass_key": pass_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex(),
    }
    try:
        invite = sign_and_append(deps.engine, deps.identity, room_id, "invite", fields, now)
    except EntryRefused as error:
        raise JoinError(str(error)) from error
    keys.add(invite, InviteKey(pass_key, room_id, invitee, expires))
    room = open_room(deps, room_id)
    with room.lock:
        create = room.log.get(room_id).to_json()
    card = {
        "room": room_id,
        "room_name": room_name(room),
        "create": create,
        "invite": invite,
        "inviter_node": deps.engine.own_node,
        "inviter_identity": deps.own_key,
        "expires": expires,
    }
    try:
        call_rpc(deps, person["node"], person["via_room"], CARD_METHOD, card)
    except JoinError as error:
        log.info("invite: card not delivered: %s", error)
        return {"invite": invite, "delivered": False}
    return {"invite": invite, "delivered": True}

"""The two rpc methods an invite uses: `invite_card` (we are invited), `invite_pass` (we invited).

Part of membership/join/invite. Both run on the inbox thread and reach us only from a
link-authenticated member of the room the frame names (the rpc router's policy), so
`sender.node` and `sender.key` are who they say. Handlers read stores and sign; they never send.
Registered through `SyncEngine.register_rpc` (the router U35 added), not a frame type of their own.
"""

from collections.abc import Callable
from typing import Any

from signal_rooms.checks import (
    CheckError,
    any_object,
    check_object,
    hex_field,
    int_field,
    text_field,
)
from signal_rooms.log import LOG_KIND, EntryError, validate_entry
from signal_rooms.log.entries.fields import KEY, NODE
from signal_rooms.log.rules import PassClaim, can_invite, is_member, sign_pass
from signal_rooms.membership.join.deps import JoinDeps
from signal_rooms.membership.join.invite.keys import InviteKeys
from signal_rooms.membership.join.invite.rpc_call import CARD_METHOD, PASS_METHOD
from signal_rooms.membership.join.invite.send import INVITE_LIFETIME_S
from signal_rooms.membership.join.invite_cards import add_card
from signal_rooms.membership.join.joiner import is_current_room, is_only_reviewing
from signal_rooms.pairing import PairingError, verify_create
from signal_rooms.signing import RecordError, verify_record
from signal_rooms.store import counts_as_blocked
from signal_rooms.sync import Sender

MAX_SKEW_S = 300  # clocks of two installs may differ a little
_HASH = hex_field(64)
_CARD_ARGS = {
    "room": _HASH,
    "room_name": text_field(100),
    "create": any_object(),
    "invite": _HASH,
    "inviter_node": NODE,
    "inviter_identity": KEY,
    "expires": int_field(),
}
_PASS_ARGS = {"room": _HASH, "invite": _HASH}


def _store_card(deps: JoinDeps, args: dict[str, Any], sender: Sender) -> dict[str, Any]:
    """`invite_card`: keep the card if it really comes from its named inviter."""
    try:
        card = check_object(args, _CARD_ARGS, what="card")
        verify_create(card["room"], card["create"])
        name = validate_entry(verify_record(card["create"], kind=LOG_KIND).body)["name"]
    except (CheckError, PairingError, RecordError, EntryError) as error:
        raise ValueError(f"bad invite card: {error}") from error
    if card["inviter_node"] != sender.node or card["inviter_identity"] != sender.key:
        raise ValueError("the card isn't from the person it names")
    now = deps.clock()
    if not now < card["expires"] <= now + INVITE_LIFETIME_S + MAX_SKEW_S:
        raise ValueError("the invite has expired or lasts too long")
    room_id = card["room"]
    if is_current_room(deps.state_dir, room_id) and not is_only_reviewing(deps.state_dir, room_id):
        raise ValueError("you already know this room")
    if counts_as_blocked(deps.state_dir, sender.key):  # the same answer: they aren't told
        return {"stored": True}
    add_card(
        deps.state_dir,
        {**card, "room_name": name, "via_room": sender.room_id, "received_at": int(now)},
        now,
    )
    return {"stored": True}


def _sign_pass(
    deps: JoinDeps, keys: InviteKeys, args: dict[str, Any], sender: Sender
) -> dict[str, Any]:
    """`invite_pass`: sign a pass for the invitee over the link node it asks from."""
    try:
        asked = check_object(args, _PASS_ARGS, what="pass request")
    except CheckError as error:
        raise ValueError(str(error)) from error
    key, now = keys.get(asked["invite"]), int(deps.clock())
    if key is None or key.room != asked["room"] or sender.key != key.invitee or now >= key.expires:
        raise ValueError("no such invite for you")
    room = deps.engine.rooms.get(key.room)
    if room is None:
        raise ValueError("no such invite for you")
    with room.lock:  # the invite must still stand: placed in the log, author may still invite
        state = room.view.current()
    invite = state.invites.get(asked["invite"])
    if invite is None or not can_invite(state, invite.author) or is_member(state, key.invitee):
        raise ValueError("this invite doesn't work any more")
    claim = PassClaim(key.room, asked["invite"], key.invitee, sender.node, now)
    deps.host.add_paired(sender.node, key.room)  # so the invitee may pull the log from us
    return {"ts": now, "sig": sign_pass(key.pass_key, claim)}


def register_invite_rpc(
    deps_for: Callable[[], JoinDeps], keys: InviteKeys, register: Callable[..., None]
) -> None:
    """Answer `invite_card` and `invite_pass`; `register` is `SyncEngine.register_rpc`.

    `deps_for` builds fresh deps per call, so a handler never holds stale parts.
    """
    register(CARD_METHOD, lambda args, sender: _store_card(deps_for(), args, sender))
    register(PASS_METHOD, lambda args, sender: _sign_pass(deps_for(), keys, args, sender))

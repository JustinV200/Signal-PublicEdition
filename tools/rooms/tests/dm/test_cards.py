"""Cards that must be refused: only the person who started a direct message can offer it, to the
one install it names, and only as a `dm_card`.
"""

import pytest

from signal_rooms.dm.cards import verify_dm
from signal_rooms.log import LOG_KIND
from signal_rooms.membership.join import JoinError
from signal_rooms.pairing import PairingError
from signal_rooms.pairing.payload import verify_create
from signal_rooms.signing import sign_record, verify_record
from signal_rooms.sync import PeerKind, Sender


@pytest.mark.parametrize("case", ["replayed", "wrong device", "ordinary room", "as an invite"])
def test_a_hostile_card_is_refused(make_world, case):
    world = make_world("abc")
    a, b = world.deps("a"), world.deps("b")
    room = world.open("a", "b")
    dm = a.engine.rooms.get(room).log.get(room)
    sender = Sender(a.engine.own_node, a.own_key, PeerKind.MEMBER, None)
    own_node, card = b.engine.own_node, dm.to_json()
    if case == "replayed":  # a third member passes on a's card as their own
        c = world.deps("c")
        sender = Sender(c.engine.own_node, c.own_key, PeerKind.MEMBER, None)
    elif case == "wrong device":
        own_node = world.deps("c").engine.own_node
    elif case == "ordinary room":
        body = {k: v for k, v in dm.body.items() if k not in ("dm_with", "dm_node")}
        card = sign_record(a.identity.identity_key, LOG_KIND, body).to_json()

    if case == "as an invite":
        assert verify_record(card, kind=LOG_KIND).hash == room  # so dm_with is what refuses it
        with pytest.raises(PairingError):
            verify_create(room, card)
    else:
        with pytest.raises(JoinError):
            verify_dm(card, b.own_key, own_node, sender)

"""Security table for the content judge: each row builds a log and items, then checks verdicts.

Rows are spec 7.7 "Signed content", "Kicked keys" and the 7.7a mode gates. Every row builds its
own room, so a row can fail alone.
"""

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fakes.content_room import ContentRoom

from signal_rooms.content import ACCEPT, PENDING, REJECT
from signal_rooms.content.chains import ItemIndex
from signal_rooms.content.judge import judge_all

OTHER_NODE = "cd" * 32


def _room(mode: str = "full_trust") -> ContentRoom:
    room = ContentRoom(mode)
    room.join(room.a)
    room.join(room.b)
    return room


def _judge(room, *items):
    index = ItemIndex()
    for item in items:
        index.add(item)
    verdicts = judge_all(index, room.view())
    return [verdicts[i.hash].status for i in items]


def chain_accepts():
    room = _room()
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    return room, [a1, a2], [ACCEPT, ACCEPT]


def kicked_after_the_recorded_item():
    room = _room()
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    a3 = room.item(room.a, 3, a2.hash)  # still carries the pre-kick head
    room.kick(room.a, 2, a2.hash)
    return room, [a1, a2, a3], [ACCEPT, ACCEPT, REJECT]


def kicked_fork_at_an_earlier_aseq():
    room = _room()
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    fork = room.item(room.a, 2, a1.hash, text="other")
    room.kick(room.a, 2, a2.hash)
    return room, [a1, a2, fork], [ACCEPT, ACCEPT, REJECT]


def kicked_item_with_a_post_kick_head():
    room = _room()
    a1 = room.item(room.a, 1, None)
    room.kick(room.a, 1, a1.hash)
    late = room.item(room.a, 2, a1.hash)  # head is now the kick
    return room, [a1, late], [ACCEPT, REJECT]


def left_member_keeps_posting():
    room = _room()
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    room.leave(room.a, 1, a1.hash)
    return room, [a1, a2], [ACCEPT, REJECT]


def equivocation_rejects_both_and_what_follows():
    room = _room()
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    twin = room.item(room.a, 2, a1.hash, text="other")
    a3 = room.item(room.a, 3, a2.hash)
    return room, [a1, a2, twin, a3], [ACCEPT, REJECT, REJECT, REJECT]


def file_version_after_the_mode_went_down():
    room = _room()
    version = room.item(room.a, 1, None, "file_version")
    room.set_mode("secure")
    return room, [version], [REJECT]


def chain_carries_on_after_a_gate_refusal():
    room = _room()
    version = room.item(room.a, 1, None, "file_version")
    room.set_mode("secure")
    return room, [version, room.item(room.a, 2, version.hash)], [REJECT, ACCEPT]


def file_version_in_a_secure_room():
    room = _room("secure")
    return room, [room.item(room.a, 1, None, "file_version")], [REJECT]


def readmitted_member_restarts_its_chain():
    room = _room()
    a1 = room.item(room.a, 1, None)
    room.kick(room.a, 1, a1.hash)
    room.reinstate(room.a)
    room.rebind(room.a)
    fresh = room.item(room.a, 2, None)
    return room, [a1, fresh], [ACCEPT, ACCEPT]


def readmitted_member_chains_onto_an_old_item():
    room = _room()
    a1 = room.item(room.a, 1, None)
    room.kick(room.a, 1, a1.hash)
    room.reinstate(room.a)
    room.rebind(room.a)
    return room, [a1, room.item(room.a, 2, a1.hash)], [ACCEPT, REJECT]


def rotated_out_owner_key_items():
    room = _room()
    o1 = room.item(room.owner, 1, None)
    o2 = room.item(room.owner, 2, o1.hash)
    fork = room.item(room.owner, 2, o1.hash, text="other")
    late = room.item(room.owner, 3, o2.hash)
    room.rotate(Ed25519PrivateKey.generate(), 2, o2.hash)
    return room, [o1, o2, fork, late], [ACCEPT, ACCEPT, REJECT, REJECT]


def unbound_endpoint():
    room = _room()
    return room, [room.item(room.a, 1, None, endpoint=OTHER_NODE)], [REJECT]


def unknown_head_and_missing_previous_wait():
    room = _room()
    unknown_head = room.item(room.a, 1, None, head="ff" * 32)
    missing_previous = room.item(room.b, 2, "dd" * 32)
    return room, [unknown_head, missing_previous], [PENDING, PENDING]


ROWS = [
    chain_accepts,
    kicked_after_the_recorded_item,
    kicked_fork_at_an_earlier_aseq,
    kicked_item_with_a_post_kick_head,
    left_member_keeps_posting,
    equivocation_rejects_both_and_what_follows,
    file_version_after_the_mode_went_down,
    chain_carries_on_after_a_gate_refusal,
    file_version_in_a_secure_room,
    readmitted_member_restarts_its_chain,
    readmitted_member_chains_onto_an_old_item,
    rotated_out_owner_key_items,
    unbound_endpoint,
    unknown_head_and_missing_previous_wait,
]


@pytest.mark.parametrize("row", ROWS, ids=lambda f: f.__name__)
def test_verdicts(row):
    room, items, expected = row()
    assert _judge(room, *items) == expected

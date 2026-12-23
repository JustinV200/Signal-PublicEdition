"""Spec 7.7 owner-recovery rows, each built on a RecoveryRoom and read off a real replay."""

import pytest
from fakes.recovery_room import RecoveryRoom, fresh_key, public_hex
from fakes.rules_script import OWNER, SIG, A, B, D, defaults

from signal_rooms.log.recovery import recovery_commit, sign_recovery

PENDING = "pending"  # a new owner who hasn't committed a recovery key yet


def _room():
    """OWNER's room with A and B in; returns the room and its head."""
    room = RecoveryRoom()
    head = room.create()
    return room, room.join(B, room.join(A, head))


def _rotate_voids_thief_end():
    room, head = _room()
    end = room.b.add(OWNER, "end", head)  # a thief with the owner's identity key
    side = room.b.add(A, "device_rebind", head, **defaults("device_rebind", 1))
    next_key = fresh_key()
    room.rotate(side, room.k0, D, next_key)
    return room, D, public_hex(next_key), {end: "voided by a rotate"}


def _transfer_good():
    room, head = _room()
    room.transfer(head, A, room.k0)
    return room, A, PENDING, {}


def _bad_signature(sign, reason):
    def build():
        room, head = _room()
        transfer = room.signed(OWNER, "transfer", head, room.k0, sign=sign(room), to=A)
        return room, OWNER, public_hex(room.k0), {transfer: reason}

    return build


def _old_key_rotate_after_transfer():
    room, head = _room()
    k2 = fresh_key()
    transfer = room.transfer(head, A, room.k0)
    commit = room.b.add(A, "recovery_commit", transfer, recovery_key=recovery_commit(k2))
    rotate = room.rotate(commit, room.k0, D, fresh_key())
    return room, A, public_hex(k2), {rotate: "not signed by the current recovery key"}


def _rotate_parent_before_transfer():
    room, head = _room()
    k2 = fresh_key()
    transfer = room.transfer(head, A, room.k0)
    room.b.add(A, "recovery_commit", transfer, recovery_key=recovery_commit(k2))
    rotate = room.rotate(head, k2, D, fresh_key())
    return room, A, public_hex(k2), {rotate: ""}


def _rotate_before_commit():
    room, head = _room()
    k2 = fresh_key()
    transfer = room.transfer(head, A, room.k0)
    rotate = room.rotate(transfer, k2, D, fresh_key())
    return room, A, PENDING, {rotate: ""}


def _leave_signed():
    room, head = _room()
    room.signed(OWNER, "leave", head, room.k0)
    return room, A, PENDING, {}


def _leave_unsigned():
    room, head = _room()
    leave = room.b.add(OWNER, "leave", head, **defaults("leave", 1))
    return room, OWNER, public_hex(room.k0), {leave: "needs the recovery signature"}


def _member_kicks_owner():
    room, head = _room()
    kick = room.b.add(A, "kick", head, member=OWNER, **defaults("kick", 1))
    return room, OWNER, public_hex(room.k0), {kick: ""}


def _manager_demotes_owner():
    room, head = _room()
    promoted = room.b.add(OWNER, "promote", head, member=A)
    demote = room.b.add(A, "demote", promoted, member=OWNER)
    return room, OWNER, public_hex(room.k0), {demote: ""}


def _wrong_key(room):
    return lambda body: sign_recovery(fresh_key(), OWNER, body)


def _other_body(room):
    return lambda body: sign_recovery(room.k0, OWNER, {**body, "to": B})


def _garbage(room):
    return lambda body: recovery_commit(room.k0) | {"sig": SIG}


ROWS = {
    "rotate voids a thief's end": _rotate_voids_thief_end,
    "transfer with a good signature": _transfer_good,
    "transfer signed by a wrong key": _bad_signature(_wrong_key, "not signed by the current"),
    "transfer signed over another body": _bad_signature(_other_body, "bad recovery signature"),
    "transfer with garbage signature bytes": _bad_signature(_garbage, "bad recovery signature"),
    "old key's rotate after a transfer": _old_key_rotate_after_transfer,
    "new key's rotate with a parent before the transfer": _rotate_parent_before_transfer,
    "new key's rotate before its commit": _rotate_before_commit,
    "owner leave with a signature": _leave_signed,
    "owner leave without a signature": _leave_unsigned,
    "member kicks the owner": _member_kicks_owner,
    "manager demotes the owner": _manager_demotes_owner,
}


@pytest.mark.parametrize("build", ROWS.values(), ids=ROWS.keys())
def test_recovery_row(build):
    room, owner, recovery, dropped = build()
    result = room.replay()
    state = result.state
    assert state.owner == owner
    if recovery == PENDING:
        assert state.recovery_pending and state.recovery_key is None
    else:
        assert state.recovery_key["public_key"] == recovery
    for entry_hash, reason in dropped.items():
        assert reason in result.dropped[entry_hash]
    assert not state.ended

"""A recovery code used more than once can freeze a room but never take it."""

import random
import time

import pytest
from fakes.recovery_room import RecoveryRoom, fresh_key, public_hex
from fakes.rules_script import M1, OWNER, A, B, C, D, defaults

from signal_rooms.log.order import replay
from signal_rooms.log.recovery import ROOM_RULES

STRANGER = "5c" * 32
REBIND = defaults("device_rebind", 1)
SETTING = defaults("setting", 1)


def _base():
    """A room with A and B in; returns it and its head."""
    room = RecoveryRoom()
    return room, room.join(B, room.join(A, room.create()))


def _honest_rotate(room, parent):
    """The owner's rotate to D on a setting under `parent`, with A and B building on it."""
    setting = room.b.add(OWNER, "setting", parent, **SETTING)
    r1 = room.rotate(setting, room.k0, D, fresh_key())
    for member in (A, B):
        room.b.add(member, "device_rebind", r1, **REBIND)
    return setting, r1


def _ancestor():
    room, p = _base()
    _, r1 = _honest_rotate(room, p)
    return room, [r1, room.rotate(p, room.k0, C, fresh_key())]


def _side_branch():
    """The thief's branch is a same-rank sibling the walk places before the honest use."""
    room, p = _base()
    setting, r1 = _honest_rotate(room, p)
    side = room.b.grind(OWNER, "device_rebind", p, setting, **REBIND)
    return room, [r1, room.rotate(side, room.k0, C, fresh_key())]


def _transfer_vs_rotate():
    room, p = _base()
    setting = room.b.add(OWNER, "setting", p, **SETTING)
    transfer = room.transfer(setting, A, room.k0)
    room.b.add(B, "device_rebind", transfer, **REBIND)
    return room, [transfer, room.rotate(p, room.k0, C, fresh_key())]


def _three_uses():
    """A decoy third use before everything else changes nothing."""
    room, p = _base()
    _, r1 = _honest_rotate(room, p)
    uses = [r1, room.rotate(p, room.k0, C, fresh_key())]
    return room, [*uses, room.rotate(room.code, room.k0, "5d" * 32, fresh_key())]


def _member_holds_code():
    """Before anyone builds on a fresh honest use, a member holding the code builds first."""
    room = RecoveryRoom()
    p = room.join(M1, room.join(B, room.join(A, room.create())))
    r1 = room.rotate(p, room.k0, D, fresh_key())
    rt = room.rotate(room.b.add(OWNER, "setting", p, **SETTING), room.k0, C, fresh_key())
    room.b.add(M1, "device_rebind", rt, **REBIND)
    return room, [r1, rt]


def _pending_joiner():
    """The thief's new owner is a pending joiner who wrote on its branch (a legal new key)."""
    room, p = _base()
    _, r1 = _honest_rotate(room, p)
    joiner = room.request("7a" * 32, p)
    return room, [r1, room.rotate(joiner, room.k0, "7a" * 32, fresh_key())]


def _new_key_is_the_code():
    """A backdated rotate whose new key is the spent code's own key (the rules accept it)."""
    room, p = _base()
    _, r1 = _honest_rotate(room, p)
    return room, [r1, room.rotate(p, room.k0, public_hex(room.k0), fresh_key())]


def _rotated_in_owner_steps_down():
    """The rotated-in owner (who never wrote on the branch) steps down with the new code K1; a
    thief with K1 rotates beside it. The room is then held by the rotate before them."""
    room, p = _base()
    k1 = fresh_key()
    r0 = room.rotate(p, room.k0, D, k1)
    step_down = room.signed(D, "step_down", r0, k1, stay_manager=True)
    room.b.add(A, "device_rebind", step_down, **REBIND)
    return room, [step_down, room.rotate(r0, k1, C, fresh_key())], D, public_hex(k1)


def _transfer_to_sibling_admit():
    """A transfer to a member admitted on a sibling branch (the rules accept it)."""
    room, p = _base()
    joiner = "7b" * 32
    request = room.request(joiner, p)
    room.b.add(OWNER, "override", request, request=request)
    return room, [room.transfer(p, joiner, room.k0), room.rotate(p, room.k0, C, fresh_key())]


CONTESTED = {
    "ancestor": _ancestor,
    "side_branch": _side_branch,
    "transfer_vs_rotate": _transfer_vs_rotate,
    "three_uses": _three_uses,
    "member_holds_code": _member_holds_code,
    "pending_joiner_new_key": _pending_joiner,
    "new_key_is_the_code": _new_key_is_the_code,
    "rotated_in_owner_steps_down": _rotated_in_owner_steps_down,
    "transfer_to_sibling_admit": _transfer_to_sibling_admit,
}


@pytest.mark.parametrize("build", CONTESTED.values(), ids=CONTESTED.keys())
def test_contested_uses_freeze(build):
    """Every contested use is dropped, the keys stay as they were, in any arrival order."""
    room, uses, *kept = build()
    owner, recovery = kept or (OWNER, public_hex(room.k0))
    room.request(STRANGER, uses[-1])
    result = room.replay()
    assert set(uses) <= set(result.dropped)
    assert result.state.owner == owner
    assert result.state.recovery_key["public_key"] == recovery
    assert STRANGER not in result.state.members

    records = room.b.verified()
    for seed in range(3):
        again = replay(random.Random(seed).sample(records, len(records)), ROOM_RULES)
        assert (again.order, again.state, again.dropped) == (
            result.order,
            result.state,
            result.dropped,
        )


def _p1():
    """An honest transfer to a non-member is refused but spends the code; a retry freezes."""
    room, head = _base()
    bad = room.transfer(head, C, room.k0)
    room.transfer(bad, A, room.k0)
    return room, OWNER, []


def _orphan():
    room, p = _base()
    _, r1 = _honest_rotate(room, p)
    room.rotate("ab" * 32, room.k0, C, fresh_key())  # parent never seen
    return room, D, [r1]


def _chained_thief():
    room, p = _base()
    _, r1 = _honest_rotate(room, p)
    room.rotate(r1, room.k0, C, fresh_key())  # built on top of the honest use
    return room, D, [r1]


SINGLE = {"P1": _p1, "orphan": _orphan, "chained": _chained_thief}


@pytest.mark.parametrize("build", SINGLE.values(), ids=SINGLE.keys())
def test_one_real_use_stands(build):
    """Orphaned or nested extra uses don't contest the one real use; an honest mistaken use that
    the rules refuse still spends the code, so its retry leaves the room as it was."""
    room, owner, placed = build()
    result = room.replay()
    assert result.state.owner == owner
    assert set(placed) <= set(result.order)


def test_spent_code_perf():
    """240 sibling uses of one code settle in one pass and freeze the room."""
    room, head = _base()
    for i in range(600):
        head = room.b.add(A if i % 2 else B, "setting", head, **SETTING)
    for i in range(240):
        room.rotate(head, room.k0, f"{i + 16:02x}" * 32, fresh_key())
    start = time.perf_counter()
    result = room.replay()
    assert time.perf_counter() - start < 2
    assert result.state.owner == OWNER

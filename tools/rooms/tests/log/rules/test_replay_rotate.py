"""A room end signed by a stolen owner key and voided by a rotate is undone (spec 7.7 row)."""

from fakes.fake_rules import DagBuilder
from fakes.rules_script import (
    FAKE_HOOKS,
    NODE,
    OWNER,
    RECOVERY,
    A,
    B,
    D,
    defaults,
    recovery_key,
)

from signal_rooms.log.order import replay
from signal_rooms.log.rules import RoomRules

SOCK = "5c" * 32  # a stranger's key


def _room_at_head():
    """Create, a code, A and B admitted; returns the builder and (create, code, head)."""
    b = DagBuilder()
    c = b.add(OWNER, "create", None, recovery_key=recovery_key(RECOVERY), name="Room",
              mode="secure", endpoint=NODE)  # fmt: skip
    code = b.add(OWNER, "code_create", c, **defaults("code_create", 1))
    head = code
    for member in (A, B):
        request = b.add(member, "join_request", head, via=code, **defaults("join_request", 1))
        head = b.add(OWNER, "override", request, request=request)
    return b, code, head


def _replay(b):
    return replay(b.verified(), RoomRules(FAKE_HOOKS))


def test_thief_end_is_voided_by_the_rotate():
    b, _, p = _room_at_head()
    end = b.add(OWNER, "end", p)  # the thief, holding the owner's identity key
    p2 = b.add(A, "device_rebind", p, endpoint="ab" * 32)
    rotate = b.add(RECOVERY, "rotate_owner_key", p2, new_key=D, **defaults("rotate_owner_key", 1))

    result = _replay(b)

    assert "voided by a rotate" in result.dropped[end]
    assert not result.state.ended
    assert result.state.owner == D
    assert {p2, rotate} <= set(result.order)


def test_thief_kick_backdated_before_the_rotate_is_voided():
    b, _, p = _room_at_head()
    legit = b.add(OWNER, "setting", p, **defaults("setting", 1))
    b.add(RECOVERY, "rotate_owner_key", legit, new_key=D, **defaults("rotate_owner_key", 1))
    kick = b.add(OWNER, "kick", p, member=B, **defaults("kick", 1))  # thief, backdated to P
    result = _replay(b)
    assert kick in result.dropped
    assert B in result.state.members


def test_stranger_admitted_by_thief_override_is_voided():
    b, code, p = _room_at_head()
    legit = b.add(OWNER, "setting", p, **defaults("setting", 1))
    b.add(RECOVERY, "rotate_owner_key", legit, new_key=D, **defaults("rotate_owner_key", 1))
    request = b.add(SOCK, "join_request", p, via=code, **defaults("join_request", 1))
    b.add(OWNER, "override", request, request=request)
    assert SOCK not in _replay(b).state.members

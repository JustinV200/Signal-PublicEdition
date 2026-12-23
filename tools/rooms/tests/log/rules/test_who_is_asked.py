"""Whose yes a join request needs: forked logs through the real order and rules."""

import pytest
from fakes.fake_rules import DagBuilder
from fakes.rules_script import (
    FAKE_HOOKS,
    M1,
    NODE,
    OWNER,
    RECOVERY,
    RECOVERY2,
    A,
    B,
    D,
    defaults,
    recovery_key,
    recovery_sig,
)

from signal_rooms.log.order import replay
from signal_rooms.log.rules import RoomRules


class Room:
    """A new room with a join code; every entry is dated after the ones signed before it."""

    def __init__(self) -> None:
        self.dag, self.ts = DagBuilder(), 0
        create = self.add(OWNER, "create", None, name="R", mode="secure", endpoint=NODE,
                          recovery_key=recovery_key(RECOVERY))  # fmt: skip
        self.code = self.add(OWNER, "code_create", create)

    def add(self, author, op, parent, **fields) -> str:
        self.ts += 1
        return self.dag.add(author, op, parent, **defaults(op, 1) | {"ts": self.ts} | fields)

    def ask(self, key, parent) -> str:
        return self.add(key, "join_request", parent, via=self.code)

    def state(self):
        return replay(self.dag.verified(), RoomRules(FAKE_HOOKS)).state


@pytest.mark.parametrize("no", [A, B])
def test_people_let_in_on_separate_branches_are_both_asked(no):
    for name in range(6):  # which branch is ordered first depends on the hashes
        room = Room()
        start = room.add(OWNER, "setting", room.code, key="name", value=str(name))
        asked = [room.ask(key, start) for key in (A, B)]
        tips = [room.add(OWNER, "override", h, request=h) for h in asked]
        for key, tip in zip((A, B), tips, strict=True):
            room.add(key, "device_rebind", tip)
        last = replay(room.dag.verified(), RoomRules(FAKE_HOOKS)).head
        request = room.ask(D, last)
        assert room.state().requests[request].voters == {OWNER, A, B}
        room.add(no, "deny", request, request=request)
        assert room.state().requests[request].status == "denied"


@pytest.mark.parametrize("how", ["leave", "hand over, then kicked", "rotate"])
def test_a_new_owner_is_asked_when_the_old_one_never_voted(how):
    """D asked before M1 was in, so only OWNER and A are asked; A alone can't let D in."""
    room = Room()
    asked = room.ask(A, room.code)
    request = room.ask(D, room.add(OWNER, "override", asked, request=asked))
    asked = room.ask(M1, request)
    tip = room.add(OWNER, "override", asked, request=asked)
    tip = room.add(OWNER, "promote", tip, member=M1)
    tip = room.add(A, "approve", tip, request=request)
    code = {"recovery_sig": recovery_sig(RECOVERY)}
    if how == "leave":
        tip = room.add(OWNER, "leave", tip, **code)
    elif how == "rotate":
        new = {"new_key": M1, "recovery_key": recovery_key(RECOVERY2)}
        tip = room.add(RECOVERY, "rotate_owner_key", tip, **new)
    else:
        tip = room.add(OWNER, "transfer", tip, to=M1, stay_manager=False, **code)
    if how != "rotate":
        tip = room.add(M1, "recovery_commit", tip, recovery_key=recovery_key(RECOVERY2))
    if how == "hand over, then kicked":
        tip = room.add(M1, "kick", tip, member=OWNER)
    state = room.state()
    assert state.owner == M1 and OWNER not in state.members and D not in state.members
    room.add(M1, "approve", tip, request=request)
    assert D in room.state().members

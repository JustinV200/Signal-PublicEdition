"""A former owner, or a thief with an owner's identity key, can't take the room back."""

import pytest
from fakes.recovery_room import RecoveryRoom, fresh_key, public_hex
from fakes.rules_script import M1, NODE, OWNER, A, B, C

from signal_rooms.log.recovery import recovery_commit


class Sold(RecoveryRoom):
    """OWNER handed the room to B, who committed `k1`; A and C are members."""

    def __init__(self, op="transfer", **fields):
        super().__init__()
        head = self.create()
        for member in (B, A, C):
            head = self.join(member, head)
        self.before = head
        self.mine = self.b.add(OWNER, "setting", head, key="name", value="mine")  # on a side branch
        tip = self.b.add(A, "device_rebind", head, endpoint=NODE)
        to = {"to": B} if op == "transfer" else {}
        self.use = self.signed(OWNER, op, tip, self.k0, beside=[self.mine], **to, **fields)
        self.k1 = fresh_key()
        self.commit = self.add(
            B, "recovery_commit", self.use, recovery_key=recovery_commit(self.k1)
        )
        self.tip = self.add(A, "device_rebind", self.commit, endpoint=NODE)

    def add(self, author, op, parent, **fields):
        return self.b.add(author, op, parent, **fields)

    def state(self):
        return self.replay().state


OPS = [("transfer", {"stay_manager": True}), ("step_down", {"stay_manager": False}), ("leave", {})]


@pytest.mark.parametrize(("op", "fields"), OPS)
@pytest.mark.parametrize(
    ("late", "extra"),
    [
        ("kick", {"member": B}),
        ("end", {}),
        ("mode_change", {"mode": "chat_only"}),
        ("promote", {"member": C}),
    ],
)
def test_nothing_the_old_owner_dates_back_undoes_a_hand_over(op, fields, late, extra):
    room = Sold(op, **fields)
    assert room.state().owner == B and room.mine in room.replay().order
    cut = {"last_aseq": None, "last_item": None} if late == "kick" else {}
    for parent in (room.before, room.mine):
        old = room.add(OWNER, late, parent, **extra, **cut)
        room.add(OWNER, "setting", old, key="name", value="x")
    result = room.replay()
    assert result.state.owner == B and B in result.state.members and not result.state.ended
    assert old in result.dropped and room.mine in result.order


def test_the_old_owner_still_counts_above_the_hand_over():
    room = Sold(stay_manager=True)
    kick = room.add(OWNER, "kick", room.tip, member=C, last_aseq=None, last_item=None)
    assert kick in room.replay().order


@pytest.mark.parametrize("second", ["transfer", "rotate"])
def test_a_second_use_ends_the_room(second):
    """Else the former owner, whom B kicked, would be a member again and get new posts."""
    room = Sold(stay_manager=False)
    room.add(B, "kick", room.tip, member=OWNER, last_aseq=None, last_item=None)
    assert OWNER not in room.state().members and not room.state().ended
    if second == "transfer":
        room.transfer(room.before, C, room.k0, stay_manager=True)
    else:
        room.rotate(room.before, room.k0, "ab" * 32, fresh_key())
    assert room.state().ended


def test_the_owner_carries_on_after_a_hand_over_that_didnt_count():
    """Two managers were rid of B while OWNER, offline, handed the room to B."""
    room = RecoveryRoom()
    head = room.create()
    for member in (M1, A, B):
        head = room.join(member, head)
    for manager in (M1, A):
        head = room.b.add(OWNER, "promote", head, member=manager)
    kick = room.b.add(M1, "kick", head, member=B, last_aseq=None, last_item=None)
    tip = room.b.add(A, "device_rebind", kick, endpoint=NODE)
    use = room.transfer(head, B, room.k0)
    late = room.b.add(OWNER, "kick", tip, member=A, last_aseq=None, last_item=None)
    result = room.replay()
    assert use in result.dropped and late in result.order and result.state.owner == OWNER


@pytest.mark.parametrize(
    ("late", "fields"),
    [
        ("mode_change", {"mode": "chat_only"}),
        ("kick", {"member": B, "last_aseq": None, "last_item": None}),
    ],
)
def test_a_refused_use_holds_back_what_is_built_on_it(late, fields):
    """B's votes sit side by side, so the hand-over comes up before the last one is placed."""
    room = RecoveryRoom()
    head = room.create()
    for member in (A, C):
        head = room.join(member, head)
    request = room.request(B, head)
    last = room.b.add(A, "approve", request, request=request)
    under = room.b.grind(C, "approve", request, below=last, request=request)
    mine = room.b.add(OWNER, "approve", request, request=request)
    use = room.transfer(under, B, room.k0, beside=[mine], stay_manager=False)
    commit = room.b.add(B, "recovery_commit", use, recovery_key=recovery_commit(fresh_key()))
    room.b.add(B, "kick", commit, member=OWNER, last_aseq=None, last_item=None)
    room.b.add(OWNER, late, use, **fields)
    state = room.replay().state
    assert state.owner == B and B in state.members and OWNER not in state.members


def test_a_second_hand_over_beside_the_commit_is_protected_too():
    """A's entry sits beside B's commit, and B hands on from there."""
    room = Sold(stay_manager=False)
    side = room.add(A, "device_rebind", room.use, endpoint=NODE)
    blind = room.signed(B, "transfer", side, room.k1, to=C, stay_manager=False)
    assert blind in room.replay().dropped  # neither sits on B's commit nor names it
    room = Sold(stay_manager=False)
    side = room.add(A, "device_rebind", room.use, endpoint=NODE)
    room.signed(B, "transfer", side, room.k1, to=C, beside=[room.commit], stay_manager=False)
    room.add(B, "kick", room.use, member=C, last_aseq=None, last_item=None)
    assert room.state().owner == C


def test_a_rival_commit_by_a_thief_doesnt_replace_the_recovery_key():
    room = Sold(stay_manager=False)
    k2 = fresh_key()
    rival = room.b.grind(
        B, "recovery_commit", room.use, below=room.commit, recovery_key=recovery_commit(k2)
    )
    room.add(B, "kick", rival, member=A, last_aseq=None, last_item=None)
    assert room.state().recovery_key["public_key"] == public_hex(room.k1)


@pytest.mark.parametrize("was_in", [True, False])
def test_rotate_to_a_new_pc_and_the_thiefs_kick_from_before(was_in):
    room = RecoveryRoom()
    head = room.create()
    for member in (M1, A, *([C] if was_in else [])):
        head = room.join(member, head)
    tip = room.b.add(A, "device_rebind", head, endpoint=NODE)
    room.rotate(tip, room.k0, C if was_in else "ab" * 32, fresh_key())
    room.b.add(OWNER, "kick", head, member=M1, last_aseq=None, last_item=None)
    state = room.replay().state
    new = C if was_in else "ab" * 32
    assert state.owner == new and new in state.members and OWNER not in state.members
    assert M1 in state.members and (state.endpoints.get(new) is not None) is was_in


def test_a_former_owner_who_gets_the_room_back_can_run_it():
    """B hands it back from a branch beside OWNER's own hand-over, which only names that branch."""
    room = Sold(stay_manager=True)
    back = room.signed(B, "transfer", room.mine, room.k1, to=OWNER, beside=[room.tip])
    room.add(OWNER, "recovery_commit", back, recovery_key=recovery_commit(fresh_key()))
    assert room.state().owner == OWNER and not room.state().recovery_pending


def test_a_named_entry_that_conflicts_doesnt_hold_up_the_hand_over():
    """OWNER's older setting lost to their newer one; M1, kicked later, dates back a kick of B."""
    for nonce in range(40):
        room = RecoveryRoom()
        head = room.create()
        for member in (M1, A, B):
            head = room.join(member, head)
        head = room.b.add(OWNER, "promote", head, member=M1)
        start = room.b.add(A, "device_rebind", head, endpoint=NODE)
        older = room.b.add(OWNER, "setting", start, key="name", value=f"old{nonce}")
        side = room.b.add(B, "device_rebind", start, endpoint=NODE)
        newer = room.b.add(OWNER, "setting", side, key="name", value="new")
        use = room.transfer(newer, B, room.k0, beside=[older], stay_manager=False)
        commit = room.b.add(B, "recovery_commit", use, recovery_key=recovery_commit(fresh_key()))
        room.b.add(B, "kick", commit, member=M1, last_aseq=None, last_item=None)
        room.b.add(M1, "kick", start, member=B, last_aseq=None, last_item=None)
        assert room.replay().state.owner == B


def _asked_side_by_side(room: RecoveryRoom, joiner: str, voters: list[str]):
    """OWNER, M1 and A are in. `joiner` asks and `voters` say yes, each on a branch of their own.
    Returns the request, its parent and the votes."""
    head = room.create()
    for member in (M1, A):
        head = room.join(member, head)
    request = room.request(joiner, head)
    return request, head, [room.b.add(v, "approve", request, request=request) for v in voters]


def test_a_voter_who_dates_back_a_leave_doesnt_undo_the_hand_over():
    room = RecoveryRoom()
    _, before, votes = _asked_side_by_side(room, B, [OWNER, M1, A])
    use = room.transfer(votes[2], B, room.k0, beside=[votes[0]], stay_manager=False)
    room.b.add(B, "recovery_commit", use, recovery_key=recovery_commit(fresh_key()))
    room.b.add(M1, "leave", before, last_aseq=None, last_item=None)
    state = room.replay().state
    assert state.owner == B and M1 not in state.members


def test_a_new_owner_by_rotate_still_has_their_own_vote():
    """A takes over with the code before voting on B's request: A's yes finishes it."""
    room = RecoveryRoom()
    request, _, (mine,) = _asked_side_by_side(room, B, [OWNER])
    last = room.b.add(M1, "approve", mine, request=request)
    use = room.rotate(last, room.k0, A, fresh_key())
    assert B not in room.replay().state.members
    room.b.add(A, "approve", use, request=request)
    assert B in room.replay().state.members


@pytest.mark.parametrize("op", ["transfer", "leave"])
def test_someone_the_new_owner_kicked_lets_nobody_in_with_an_old_entry(op):
    """B is let in by votes side by side, and M1, who voted, lets C in on an old parent after B's
    kick. For the leave, B is next in line by a promotion that is refused until B is in."""
    for _ in range(12):  # what is ordered first depends on the hashes
        room = RecoveryRoom()
        _, start, votes = _asked_side_by_side(room, B, [OWNER, M1, A])
        may = room.b.add(OWNER, "grant", votes[0], member=M1, grant="approve_joins")
        tip = votes[2]
        if op == "leave":
            tip = room.b.add(OWNER, "promote", tip, member=B)
        to = {"to": B, "stay_manager": False} if op == "transfer" else {}
        use = room.signed(OWNER, op, tip, room.k0, beside=[may, votes[1]], **to)
        commit = room.b.add(B, "recovery_commit", use, recovery_key=recovery_commit(fresh_key()))
        room.b.add(B, "kick", commit, member=M1, last_aseq=None, last_item=None)
        asked = room.request(C, start)
        room.b.add(M1, "override", asked, request=asked)
        state = room.replay().state
        assert state.owner == B and not {C, M1} & set(state.members)

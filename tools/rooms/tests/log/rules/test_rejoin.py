"""Coming back after a kick or a leave: only what was signed on top of it counts.

Forked logs through the real order and rules. B is in, is kicked, and asks again while the owner
is offline; what each side then signs crosses.
"""

import pytest
from fakes.fake_rules import DagBuilder
from fakes.rules_script import (
    FAKE_HOOKS,
    M1,
    M2,
    NODE,
    OWNER,
    RECOVERY,
    A,
    B,
    C,
    D,
    defaults,
    recovery_key,
)

from signal_rooms.log.order import ReplayResult, replay
from signal_rooms.log.rules import RoomRules


class Room:
    """A room with managers M1 and M2, plain member A, and B kicked by the owner."""

    def __init__(self) -> None:
        self.dag = DagBuilder()
        create = self.dag.add(OWNER, "create", None, name="R", mode="secure", endpoint=NODE,
                              recovery_key=recovery_key(RECOVERY))  # fmt: skip
        self.tip = self.code = self.add(OWNER, "code_create", create)
        # Before B is a member: the rules refuse an invite for one.
        self.tip = self.invite = self.add(OWNER, "invite", self.tip, invitee=B)
        for key in (M1, M2, A, B):
            asked = self.add(key, "join_request", self.tip, via=self.code)
            self.tip = self.add(OWNER, "override", asked, request=asked)
        for key in (M1, M2):
            self.tip = self.add(OWNER, "promote", self.tip, member=key)
        self.tip = self.add(OWNER, "grant", self.tip, member=A, grant="approve_joins")
        self.kick = self.add(OWNER, "kick", self.tip, member=B)

    def add(self, author: str, op: str, parent: str, **fields) -> str:
        """Sign an entry on `parent`; returns its hash."""
        return self.dag.add(author, op, parent, **{**defaults(op, 1), **fields})

    def ask(self, parent: str, via: str = "code") -> str:
        """B asks to join, with the code or by accepting the invite."""
        if via == "code":
            return self.add(B, "join_request", parent, via=self.code)
        return self.add(B, "invite_accept", parent, invite=self.invite)

    def replay(self) -> ReplayResult:
        return replay(self.dag.verified(), RoomRules(FAKE_HOOKS))

    def has_b(self) -> bool:
        return B in self.replay().state.members


@pytest.mark.parametrize("via", ["code", "invite"])
@pytest.mark.parametrize("beside", [False, True])
@pytest.mark.parametrize("end", ["kick", "leave"])
def test_a_crossed_request_never_undoes_a_later_kick_or_leave(end, beside, via):
    """A lets B in on a new request while the owner reinstates B; then B is out for good."""
    room = Room()
    kick = room.kick
    # `beside`: the request's parent isn't an ancestor of the end, yet is ordered after it.
    parent = room.add(A, "device_rebind", kick) if beside else kick
    asked = room.ask(parent, via)
    room.add(A, "override", asked, request=asked)
    assert room.has_b()
    back = room.add(OWNER, "reinstate", kick, member=B)
    assert room.has_b()
    author, fields = (OWNER, {"member": B}) if end == "kick" else (B, {})
    out = room.add(author, end, back, **fields)
    assert not room.has_b()
    again = room.ask(out)
    room.add(OWNER, "override", again, request=again)
    assert room.has_b()  # a new request, signed on the end, works


def test_a_crossed_reinstate_never_undoes_a_later_kick():
    room = Room()
    beside = room.add(A, "device_rebind", room.kick)
    fields = {**defaults("join_request", 1), "via": room.code}
    # Sorted before `beside`, so what follows it is too: the reinstate's parent comes last.
    asked = room.dag.grind(B, "join_request", room.kick, below=beside, **fields)
    let_in = room.add(M1, "override", asked, request=asked)
    out = room.add(M1, "kick", let_in, member=B)
    room.add(M2, "device_rebind", out)  # another manager has seen it
    room.add(OWNER, "reinstate", beside, member=B)  # the owner hadn't
    assert not room.has_b()


def test_what_a_member_signs_counts_whichever_entry_let_them_back_in():
    """B acts on M1's override, then leaves; the owner's reinstate from before arrives after."""
    room = Room()
    asked = room.ask(room.kick)
    let_in = room.add(M1, "override", asked, request=asked)
    rebind = room.add(B, "device_rebind", let_in, endpoint="77" * 32)
    room.add(OWNER, "reinstate", room.kick, member=B)
    assert rebind in room.replay().order
    room.add(B, "leave", rebind)
    assert not room.has_b()


def test_a_leave_counts_when_the_votes_that_let_its_author_in_are_reordered():
    room = Room()
    tip = asked = room.add(C, "join_request", room.kick, via=room.code)
    for voter in (OWNER, M1):
        tip = room.add(voter, "approve", tip, request=asked)
    votes = [room.add(voter, "approve", tip, request=asked) for voter in (M2, A)]
    last = room.replay().head  # the vote C saw complete the join
    room.add(C, "leave", last)
    room.add(M1, "device_rebind", last)  # anchors that vote, so the other one is now the last
    result = room.replay()
    assert result.order.index(last) < max(map(result.order.index, votes))
    assert C not in result.state.members


def test_a_crossed_leave_isnt_dropped_as_a_conflict():
    """The owner promotes A while A leaves: A still goes."""
    room = Room()
    room.add(OWNER, "promote", room.kick, member=A)
    room.add(A, "leave", room.kick)
    assert A not in room.replay().state.members


@pytest.mark.parametrize("fork", ["leave", "kick"])
@pytest.mark.parametrize("removal", ["kick", "demote", "leave"])
def test_two_removed_managers_cant_undo_a_kick_everyone_has_seen(removal, fork):
    """They build on each other's old-dated entries, to be ordered ahead of the owner's kick."""
    room = Room()
    tip = room.add(A, "device_rebind", room.kick)
    for key in (M1, M2):
        if removal == "leave":
            room.add(key, "leave", room.tip)  # dated back: beside the kick
        else:
            tip = room.add(OWNER, removal, tip, member=key)
    room.add(A, "device_rebind", tip)
    if fork == "leave":
        gone, first, second = room.add(B, "leave", room.tip), M1, M2
    else:
        gone, first, second = room.add(M1, "kick", room.tip, member=B), M2, M1
    asked = room.ask(gone)
    let_in = room.add(first, "override", asked, request=asked)
    room.add(second, "device_rebind", let_in)
    result = room.replay()
    assert room.kick in result.order and B not in result.state.members


NEW_OWNER = "0f" * 32


def test_a_stolen_owner_key_cant_undo_the_rotate_away_from_it():
    """The thief "kicks" the recovery key, to unprotect the rotate, and ends the room from before
    everything else. Neither needs the recovery code."""
    room = Room()
    tip = room.add(M1, "device_rebind", room.kick)
    rotate = room.add(RECOVERY, "rotate_owner_key", tip, new_key=NEW_OWNER)
    room.add(M2, "device_rebind", rotate)
    create = room.dag.verified()[0].hash
    room.add(OWNER, "kick", create, member=RECOVERY)
    room.dag.grind(OWNER, "end", create, below=room.code)
    state = room.replay().state
    assert not state.ended and state.owner == NEW_OWNER
    assert set(state.members) == {NEW_OWNER, M1, M2, A} and set(state.managers) == {M1, M2}


@pytest.mark.parametrize(
    ("hand_over", "heir"), [("transfer", M1), ("step_down", M1), ("transfer", A)]
)
def test_an_old_owner_cant_take_back_a_hand_over(hand_over, heir):
    """They date a kick of their heir, and a leave of their own, back beside the hand-over."""
    room = Room()
    tip = room.add(M1, "device_rebind", room.kick)
    handed = room.add(OWNER, hand_over, tip, **({"to": heir} if hand_over == "transfer" else {}))
    room.add(M1, "device_rebind", room.add(heir, "recovery_commit", handed))
    room.add(OWNER, "kick", room.kick, member=heir)
    room.add(OWNER, "leave", room.kick)
    assert room.replay().state.owner == heir


@pytest.mark.parametrize("on", ["before the kick", "the kick"])
def test_an_old_leave_from_a_second_device_doesnt_put_its_author_out_again(on):
    """B's second device signed it before B asked again from the first. Its number may be higher
    than the request's (it was offline) or lower; on the kick itself only a higher one counts."""
    room = Room()
    if on == "before the kick":
        old = room.add(B, "device_rebind", room.tip)
        leave = room.add(B, "leave", old, seq=90)
    else:
        leave = room.add(B, "leave", room.kick)
    asked = room.add(B, "join_request", room.kick, via=room.code, seq=20)
    room.add(OWNER, "override", asked, request=asked)
    result = room.replay()
    assert B in result.state.members and leave in result.dropped


def test_a_kick_from_before_someone_came_back_doesnt_put_them_out_again():
    """M1 kicks B without having seen the owner's kick, on an entry that is placed after it."""
    room = Room()
    asked = room.ask(room.add(M2, "device_rebind", room.kick))
    room.add(OWNER, "override", asked, request=asked)
    beside = room.dag.grind(A, "device_rebind", room.tip, below=asked, endpoint=NODE)
    late = room.add(M1, "kick", beside, member=B)
    result = room.replay()
    assert result.order.index(room.kick) < result.order.index(beside) < result.order.index(asked)
    assert room.has_b() and "older than the target's admission" in result.dropped[late]


def test_a_kicked_manager_cant_let_a_stranger_in_from_under_a_refused_entry():
    """M1 left a refused entry under everyone's head, then signs on a parent from before it."""
    room = Room()
    old = room.kick
    refused = room.add(M1, "promote", old, member=A)  # only the owner can
    tip = room.add(M1, "device_rebind", refused)
    for key in (OWNER, M2, A):
        tip = room.add(key, "device_rebind", tip)
    tip = room.add(OWNER, "kick", tip, member=M1)
    for key in (M2, A, OWNER):
        tip = room.add(key, "device_rebind", tip)
    asked = room.add(D, "join_request", old, via=room.code)
    room.add(M1, "override", asked, request=asked)
    members = room.replay().state.members
    assert M1 not in members and D not in members


def test_an_entry_never_conflicts_with_what_it_sits_on():
    """The vote that lets D in waits for D's late request, and what sits on it is in play meanwhile:
    M1's kick must not lose to the promote and demote right under it."""
    room = Room()
    asked = room.add(D, "join_request", room.code, via=room.code)  # on a branch of its own
    tip = room.add(OWNER, "override", room.kick, request=asked)
    for op in ("promote", "demote"):
        tip = room.add(OWNER, op, tip, member=D)
    out = room.add(M1, "kick", tip, member=D)
    assert out in room.replay().states


def test_a_kick_on_a_vote_for_the_admission_counts_however_the_log_is_reordered():
    """D's request is on a branch of its own, so a kick above the vote can be placed with marks
    from before it."""
    room = Room()
    asked = room.add(D, "join_request", room.code, via=room.code)
    tip = room.add(M1, "override", room.kick, request=asked)
    tip = room.add(A, "device_rebind", tip)
    room.add(OWNER, "kick", tip, member=D)
    assert D not in room.replay().state.members


@pytest.mark.parametrize("signed", ["beside the mode down", "needless, before it"])
def test_an_old_opt_in_never_counts_after_a_later_raise(signed):
    """A's opt-in lost to a mode down signed at the same time, or did nothing when signed. When the
    owner raises the mode again A is asked again: that opt-in must not count then."""
    room = Room()

    def change(parent: str, mode: str) -> str:
        return room.add(OWNER, "mode_change", parent, mode=mode)

    tip = change(room.kick, "full_trust")
    if signed == "needless, before it":
        tip = room.add(A, "opt_in", tip, mode="full_trust")
    old = room.add(A, "opt_in", tip, mode="full_trust")
    lowered = change(tip if signed == "beside the mode down" else old, "secure")
    raised = change(lowered, "full_trust")
    assert room.replay().state.member_modes[A] == "secure"
    room.add(A, "opt_in", raised, mode="full_trust")
    assert room.replay().state.member_modes[A] == "full_trust"


@pytest.mark.parametrize("late", ["a voter is out", "a voter says no too", "someone else is in"])
def test_an_admission_by_votes_side_by_side_outlasts_a_late_entry(late):
    """Everyone let D in, each on their own branch. Then an entry from before turns up: M1's leave
    or deny, ordered ahead of M1's vote, or the vote that lets C in, ahead of D's request."""
    for name in range(8):  # what is ordered first depends on the hashes
        room = Room()
        start = room.add(OWNER, "setting", room.kick, key="name", value=str(name))
        asked = room.add(D, "join_request", start, via=room.code)
        votes = [room.add(key, "approve", asked, request=asked) for key in (OWNER, M1, M2, A)]
        room.add(D, "device_rebind", votes[-1])
        assert D in room.replay().state.members
        if late == "a voter is out":
            room.add(M1, "leave", start)
        elif late == "a voter says no too":
            room.add(M1, "deny", asked, request=asked)
        else:
            other = room.add(C, "join_request", start, via=room.code)
            in_first = room.add(M2, "override", other, request=other)
            room.add(M1, "device_rebind", in_first)  # an authority built on it: it goes first
        members = room.replay().state.members
        assert D in members
        assert (M1 in members) is (late != "a voter is out")
        assert (C in members) is (late == "someone else is in")

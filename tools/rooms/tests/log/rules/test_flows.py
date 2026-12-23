"""Flows through the rules: joins, succession, one owner at every place, ranks, modes."""

from dataclasses import fields as dataclass_fields
from dataclasses import replace

import pytest
from fakes.rules_script import (
    M1,
    M2,
    OWNER,
    RECOVERY,
    RECOVERY2,
    A,
    B,
    C,
    D,
    Script,
    recovery_key,
    recovery_sig,
)

from signal_rooms.log.rules import RoomState, is_manager, is_member
from signal_rooms.log.rules.state import (
    CLOSED_BY_MEMBERSHIP,
    CLOSED_BY_REQUEST,
    STATUS_ADMITTED,
)


def test_join_needs_every_member_or_an_override():
    script = Script.standard()
    members = sorted(script.state.members)
    request = script.add(C, "join_request", via=script.code).hash
    for member in members[:-1]:
        script.add(member, "approve", request=request)
    assert not is_member(script.state, C)
    script.add(members[-1], "approve", request=request)
    assert is_member(script.state, C)
    # One denial keeps a joiner out: everyone else's approval is refused afterwards.
    denied = script.add(D, "join_request", via=script.code).hash
    script.add(A, "deny", request=denied)
    assert script.try_(B, "approve", request=denied) is not None
    assert script.try_(OWNER, "override", request=denied) is not None
    assert not is_member(script.state, D)


@pytest.mark.parametrize(
    ("demoted", "leave_op", "heir", "old_owner_stays"),
    [
        ((), "leave", M1, False),  # earliest-promoted manager
        ((M1, M2), "leave", M1, False),  # no managers: longest-standing member
        ((), "step_down", M1, True),
        ((M1, M2), "step_down", M1, True),
        ((M1,), "leave", M2, False),  # M2 is a manager; M1 is longer-standing but plain
    ],
)
def test_succession(demoted, leave_op, heir, old_owner_stays):
    script = Script.standard()
    for key in demoted:  # demoted managers fall back to their standing
        script.add(OWNER, "demote", member=key)
    extra = {"recovery_sig": recovery_sig(RECOVERY)} if leave_op == "leave" else {}
    if leave_op == "step_down":
        extra["stay_manager"] = True
    script.add(OWNER, leave_op, **extra)
    state = script.state
    assert state.owner == heir
    assert state.recovery_pending and state.recovery_key is None
    assert is_manager(state, OWNER) == old_owner_stays
    assert is_member(state, OWNER) == old_owner_stays


def _invariants(script):
    state = script.state
    assert state.owner in state.members
    assert state.owner not in state.managers
    assert not state.kicked & set(state.members)
    assert set(state.managers) <= set(state.members)


def test_exactly_one_owner_at_every_place():
    script = Script.standard()
    steps = [
        (OWNER, "kick", {"member": B}),
        (OWNER, "reinstate", {"member": B}),
        (OWNER, "promote", {"member": A}),
        (M1, "kick", {"member": B}),
        (OWNER, "transfer", {"to": M1}),
        (M1, "recovery_commit", {}),
        (M1, "demote", {"member": M2}),
        (M1, "setting", {"key": "name", "value": "X"}),
        (M1, "transfer", {"to": OWNER, "recovery_sig": recovery_sig(RECOVERY2)}),
        (OWNER, "recovery_commit", {}),
        (OWNER, "leave", {"recovery_sig": recovery_sig(RECOVERY2)}),
        (
            A,
            "recovery_commit",
            {"recovery_key": recovery_key(RECOVERY)},
        ),  # A, the earliest-promoted manager, now owns the room
    ]
    for author, op, fields in steps:
        script.add(author, op, **fields)
        _invariants(script)
    assert script.state.owner is not None
    old_owner = script.state.owner
    script.add(RECOVERY, "rotate_owner_key", new_key=D, recovery_key=recovery_key(RECOVERY2))
    _invariants(script)
    assert script.state.owner == D and old_owner not in script.state.members


@pytest.mark.parametrize(
    ("small", "big"),
    [
        ((RECOVERY, "rotate_owner_key"), (OWNER, "setting")),
        ((OWNER, "setting"), (M1, "setting")),
        ((M1, "setting"), (M2, "setting")),
        ((M2, "setting"), (A, "device_rebind")),
        ((M1, "kick"), (M1, "setting")),
    ],
)
def test_rank_orders_by_priority(small, big):
    script = Script.standard()
    ranks = []
    for author, op in (small, big):
        fields = {"kick": {"member": B}, "rotate_owner_key": {"new_key": D}}.get(op, {})
        entry = script._entry(author, op, None, fields)  # noqa: SLF001 - rank needs only a view
        ranks.append(script.rules.rank(script.state, entry))
    assert ranks[0] < ranks[1]


def test_subject():
    script = Script.standard()
    request = script.add(C, "join_request", via=script.code).hash
    view = script._entry  # noqa: SLF001
    approve_a = view(A, "approve", None, {"request": request})
    approve_b = view(B, "approve", None, {"request": request})
    deny_a = view(A, "deny", None, {"request": request})
    assert script.rules.subject(approve_a) != script.rules.subject(approve_b)
    assert script.rules.subject(approve_a) == script.rules.subject(deny_a)
    assert script.rules.subject(view(A, "clear", None, {})) is None
    rotate = view(RECOVERY, "rotate_owner_key", None, {"new_key": D})
    assert script.rules.subject(rotate) is None  # a rotate never conflicts (Forks exception)


def test_mode_down_for_all_up_by_opt_in():
    script = Script.standard()
    script.add(OWNER, "mode_change", mode="full_trust")
    script.add(A, "opt_in", mode="full_trust")
    script.add(OWNER, "mode_change", mode="secure")
    assert set(script.state.member_modes.values()) == {"secure"}
    script.add(OWNER, "mode_change", mode="full_trust")
    assert script.state.member_modes[A] == "secure"  # up needs A's own opt-in
    script.add(A, "opt_in", mode="full_trust")
    assert script.state.member_modes[A] == "full_trust"


def test_pending_join_survives_an_owner_rotate():
    script = Script.standard()
    request = script.add(C, "join_request", via=script.code).hash
    script.add(OWNER, "approve", request=request)
    script.add(RECOVERY, "rotate_owner_key", new_key=D)
    voters = sorted(script.state.requests[request].voters - {D})
    for member in voters[:-1]:
        script.add(member, "approve", request=request)
    assert not is_member(script.state, C)
    script.add(voters[-1], "approve", request=request)  # the owner's earlier vote carried over
    assert is_member(script.state, C)


# Fields no `check` reads (applies only write them), so roles_key may ignore them.
UNREAD_BY_CHECKS = {"room_id", "settings", "endpoints", "counter"}


def _changed(value):
    """A different value of the same kind."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, frozenset):
        return value | {"zz"}
    if isinstance(value, dict):  # an entry of the same kind as those there (a Cutoff, say)
        return {**value, "zz": next(iter(value.values()), 1)}
    return "zz" if value is None or isinstance(value, str) else value + 1


def test_roles_key_covers_every_field_a_check_reads():
    """A field left out of roles_key would let parked entries be dropped silently."""
    script = Script.standard()
    script.add(OWNER, "kick", member=B)
    state = script.state
    base = script.rules.roles_key(state)
    for field in dataclass_fields(RoomState):
        if field.name in UNREAD_BY_CHECKS:
            continue
        moved = replace(state, **{field.name: _changed(getattr(state, field.name))})
        assert script.rules.roles_key(moved) != base, f"roles_key ignores {field.name}"


@pytest.mark.parametrize("vote", ["approve", "override"])
@pytest.mark.parametrize(
    ("confirmed", "changed_to", "admitted_at"),
    [
        ("secure", "full_trust", "secure"),  # raised after the confirm
        ("full_trust", "chat_only", "chat_only"),  # lowered after the confirm
    ],
)
def test_a_joiner_is_admitted_at_no_more_than_the_mode_they_confirmed(
    vote, confirmed, changed_to, admitted_at
):
    script = Script.standard()  # a secure room
    request = script.add(C, "join_request", via=script.code, mode=confirmed).hash
    script.add(OWNER, "mode_change", mode=changed_to)
    if vote == "override":
        script.add(OWNER, "override", request=request)
    else:
        for member in sorted(script.state.members):
            script.add(member, "approve", request=request)
    assert script.state.member_modes[C] == admitted_at
    if changed_to == "full_trust":  # the raise then applies the usual way: they opt in
        script.add(C, "opt_in", mode=changed_to)
        assert script.state.member_modes[C] == changed_to


@pytest.mark.parametrize(
    ("kicked_at", "changed_to", "back_at"),
    [
        ("secure", "full_trust", "secure"),  # raised while they were out
        ("full_trust", "chat_only", "chat_only"),  # lowered while they were out
    ],
)
def test_a_reinstated_member_returns_at_no_more_than_their_old_mode(kicked_at, changed_to, back_at):
    script = Script.standard()  # a secure room; A is a member
    if kicked_at == "full_trust":
        script.add(OWNER, "mode_change", mode=kicked_at)
        script.add(A, "opt_in", mode=kicked_at)
    script.add(OWNER, "kick", member=A)
    script.add(OWNER, "mode_change", mode=changed_to)
    script.add(OWNER, "reinstate", member=A)
    assert script.state.member_modes[A] == back_at
    if changed_to == "full_trust":
        script.add(A, "opt_in", mode=changed_to)
        assert script.state.member_modes[A] == changed_to


def test_a_mode_down_while_someone_is_out_caps_what_they_return_with():
    script = Script.standard()  # a secure room; A is a member
    script.add(OWNER, "kick", member=A)
    cut = script.state.cutoffs[A]
    script.add(OWNER, "mode_change", mode="chat_only")
    script.add(OWNER, "mode_change", mode="secure")  # raised again before the reinstate
    assert script.state.cutoffs[A] == cut  # still the same cut-off to the content rules
    script.add(OWNER, "reinstate", member=A)
    assert script.state.member_modes[A] == "chat_only"


@pytest.mark.parametrize(
    ("case", "closed_by"),
    [
        ("older_still_open", CLOSED_BY_REQUEST),
        ("joined_and_left", CLOSED_BY_REQUEST),
        ("reinstated_and_kicked", CLOSED_BY_MEMBERSHIP),
        ("reinstated_and_left", CLOSED_BY_MEMBERSHIP),
    ],
)
def test_a_newer_request_closes_the_joiners_older_one(case, closed_by):
    """And so does anything else newer that happens to their membership (log/rules/requests.py)."""
    script = Script.standard()
    if case.startswith("reinstated"):  # C is in, is kicked and asks again
        first = script.join(C)
        script.add(OWNER, "kick", member=C)
    older = script.add(C, "join_request", via=script.code).hash  # confirmed Full trust
    script.add(OWNER, "approve", request=older)
    if case.startswith("reinstated"):  # let back in without that request, then out again
        script.add(OWNER, "reinstate", member=C)
        assert script.state.requests[first].status == STATUS_ADMITTED
        if case == "reinstated_and_kicked":
            script.add(OWNER, "kick", member=C)
    else:
        newer = script.add(C, "join_request", via=script.code, mode="secure").hash
        if case == "joined_and_left":
            script.add(OWNER, "override", request=newer)
    if case.endswith("left"):
        script.add(C, "leave")
    script.add(OWNER, "mode_change", mode="full_trust")
    assert script.state.requests[older].closed_by == closed_by
    assert script.try_(OWNER, "override", request=older) == "join request already denied"
    assert script.try_(A, "approve", request=older) == "join request already denied"

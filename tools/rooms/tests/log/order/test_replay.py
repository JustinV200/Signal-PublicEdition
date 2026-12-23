"""Replay tests: arrival-order independence, the rotate exception, waiting and equivocation."""

import random

import pytest
from fakes.fake_rules import DagBuilder, FakeRules
from fakes.order_dags import (
    fork_then_same_subject,
    rekick_after_rejoin,
    self_anchored_backdate,
    thief_backdates_after_rotate,
    thief_kick_anchored_by_manager,
    voided_anchor,
)
from fakes.rules_script import (
    FAKE_HOOKS,
    NODE,
    OWNER,
    RECOVERY,
    A,
    B,
    defaults,
    recovery_key,
)

from signal_rooms.log.order import replay
from signal_rooms.log.rules import RoomRules

RULES = FakeRules()


def fork_with_conflicting_setting():
    b = DagBuilder()
    c = b.create("owner", "rec")
    j = b.add("m1", "join", c)
    b.add("owner", "setting", j, key="name", value="a")
    s2 = b.add("m1", "setting", j, key="name", value="b")
    b.add("m1", "note", s2, n=1)
    return b


def managers_and_kick_fork():
    b = DagBuilder()
    c = b.create("owner", "rec")
    h = b.add("m1", "join", c)
    h = b.add("m2", "join", h)
    h = b.add("x", "join", h)
    h = b.add("owner", "promote", h, member="m1")
    p = b.add("owner", "promote", h, member="m2")
    b.add("m1", "kick", p, member="x")
    b.add("m2", "kick", p, member="x")
    b.add("x", "note", p, n=1)
    return b


def rotate_dag():
    """Owner key "stolen": its kick of x sits on a branch beside the recovery key's rotate."""
    b = DagBuilder()
    c = b.create("owner", "rec")
    h = b.add("x", "join", c)
    h = b.add("y", "join", h)
    h = b.add("owner", "promote", h, member="y")
    old = b.add("owner", "note", h, n=1)  # an ancestor of the rotate: stays
    kick = b.add("owner", "kick", old, member="x")
    x_note = b.add("x", "note", kick, n=2)
    b.add("rec", "rotate_owner_key", old, new_key="new")
    side = b.grind("owner", "setting", h, old, key="topic", value="s")  # after the rotate's parent
    b.add("y", "note", side, n=3)  # a manager built on it: still voided (spec 7.7)
    return b, {"old": old, "kick": kick, "x_note": x_note, "side": side}


SHAPES = [
    fork_with_conflicting_setting,
    managers_and_kick_fork,
    lambda: rotate_dag()[0],
    lambda: fork_then_same_subject("setting")[0],
    lambda: fork_then_same_subject("mode")[0],
    lambda: rekick_after_rejoin()[0],
    lambda: self_anchored_backdate()[0],
    lambda: voided_anchor()[0],
    lambda: thief_backdates_after_rotate()[0],
    lambda: thief_kick_anchored_by_manager()[0],
]


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("build", SHAPES)
def test_same_dag_any_arrival_order(build, seed):
    records = build().verified()
    expected = replay(records, RULES)
    rng = random.Random(seed)
    for _ in range(25):
        shuffled = records[:]
        rng.shuffle(shuffled)
        got = replay(shuffled, RULES)
        assert (got.order, got.state, got.dropped) == (
            expected.order,
            expected.state,
            expected.dropped,
        )


def test_rotate_voids_the_old_key_branch():
    b, ids = rotate_dag()
    result = replay(b.verified(), RULES)
    assert result.dropped[ids["kick"]] == "voided by a rotate"
    assert ids["old"] in result.order  # old-key ancestor of the rotate stays
    assert result.state.owner == "new"
    assert {"x", "y", "new"} == set(result.state.members)  # x was not kicked
    assert result.dropped[ids["side"]] == "voided by a rotate"  # even though y built on it
    assert dict(result.state.settings) == {}
    assert ids["x_note"] in result.order  # x's later note (child of the voided kick) is placed


def test_waiting_and_equivocation():
    b = DagBuilder()
    c = b.create("owner", "rec")
    j = b.add("m1", "join", c)
    n1 = b.add("m1", "note", j, n=1)
    n2 = b.add("m1", "note", j, n=2)
    lost = b.add("m1", "note", "f" * 64, n=3)  # parent was never stored
    result = replay(b.verified(), RULES)
    assert result.waiting == (lost,)
    assert lost not in result.dropped
    assert result.equivocations == (("m1", j, tuple(sorted((n1, n2)))),)
    assert n1 in result.order and n2 in result.order


def modes_and_stale_requests_around_a_kick():
    """Concurrent mode changes, a kick and a reinstate, and votes on requests that were closed."""
    b = DagBuilder()

    def add(who, op, parent, **fields):
        return b.add(who, op, parent, **{**defaults(op, 1), **fields})

    create = b.add(
        OWNER, "create", None, name="R", mode="full_trust", endpoint=NODE,
        recovery_key=recovery_key(RECOVERY),
    )  # fmt: skip
    code = add(OWNER, "code_create", create)
    asked = add(A, "join_request", code, via=code)
    joined = add(OWNER, "override", asked, request=asked)
    kick = add(OWNER, "kick", joined, member=A)
    down = add(OWNER, "mode_change", kick, mode="secure")
    back = add(OWNER, "reinstate", down, member=A)
    add(OWNER, "mode_change", kick, mode="chat_only")  # a fork beside the first mode change
    up = add(OWNER, "mode_change", back, mode="full_trust")
    old = add(B, "join_request", up, via=code, mode="full_trust")
    new = add(B, "join_request", old, via=code, mode="secure", seq=2)
    add(OWNER, "override", new, request=old)
    # A asks again after the kick, is reinstated instead, and leaves: that request is closed too.
    again = add(A, "join_request", kick, via=code, mode="full_trust", seq=2)
    left = add(A, "leave", b.add(A, "device_rebind", back, endpoint=NODE), seq=4)
    add(OWNER, "override", left, request=again)
    return b


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_modes_and_closed_requests_converge_in_any_arrival_order(seed):
    rules = RoomRules(FAKE_HOOKS)
    records = modes_and_stale_requests_around_a_kick().verified()

    def view(replayed):  # `Cutoff.mode` is left out of equality, so compare it by name
        state = replayed.state
        return replayed.order, state, {k: c.mode for k, c in state.cutoffs.items()}

    expected = view(replay(records, rules))
    assert expected[2][A] != "full_trust" and not {A, B} & set(expected[1].members)
    rng = random.Random(seed)
    for _ in range(25):
        rng.shuffle(records)
        assert view(replay(records, rules)) == expected

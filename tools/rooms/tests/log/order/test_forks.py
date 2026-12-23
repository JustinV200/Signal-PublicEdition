"""Fork tests: priority between concurrent entries, kick-first, conflicts, late anchoring."""

import random

import pytest
from fakes.fake_rules import DagBuilder, FakeRules
from fakes.order_dags import (
    base,
    fork_then_same_subject,
    parked_conflict_blocks_child,
    rekick_after_rejoin,
    self_anchored_backdate,
    thief_backdates_after_rotate,
    thief_kick_anchored_by_manager,
    voided_anchor,
)

from signal_rooms.log.order import LogGraph, replay

RULES = FakeRules()
ROTATE = "rotate_owner_key"


# (left, right, which one is placed first); each is (author, op, fields). Left is always ground
# to a lower hash than right, so every "right" case shows rank beating the hash tiebreak.
NOTE = {"n": 1}
PRIORITY = [
    pytest.param(("owner", "note", NOTE), ("rec", ROTATE, {"new_key": "n"}), "right", id="rotate"),
    pytest.param(("m1", "note", NOTE), ("owner", "note", NOTE), "right", id="owner-first"),
    pytest.param(("m2", "note", NOTE), ("m1", "note", NOTE), "right", id="earlier-promoted"),
    pytest.param(("m1", "note", NOTE), ("m1", "kick", {"member": "a"}), "right", id="kick-first"),
    pytest.param(("a", "note", NOTE), ("b", "note", NOTE), "left", id="lower-hash"),
]


@pytest.mark.parametrize(("left", "right", "first"), PRIORITY)
def test_priority_table(left, right, first):
    b, tip, chain = base()
    right_hash = b.add(right[0], right[1], tip, **right[2])
    left_hash = b.grind(left[0], left[1], tip, right_hash, **left[2])
    result = replay(b.verified(), RULES)
    assert result.order[:chain] == tuple(r.hash for r in b.verified())[:chain]
    assert result.order[chain] == (left_hash if first == "left" else right_hash)


def test_ground_low_hash_entry_still_kicked():
    b, tip, _ = base()
    kick = b.add("m1", "kick", tip, member="a")
    note = b.grind("a", "note", tip, kick, n=1)
    result = replay(b.verified(), RULES)
    assert kick in result.order and note not in result.order
    assert note in result.dropped
    assert "a" not in result.state.members


def test_conflicts_and_late_anchoring():
    # (a) owner and manager set `name` at once: manager's loses, its child note survives
    b, tip, _ = base()
    owner_set = b.add("owner", "setting", tip, key="name", value="o")
    mgr_set = b.add("m1", "setting", tip, key="name", value="m")
    child = b.add("a", "note", mgr_set, n=1)
    topic = b.add("m1", "setting", tip, key="topic", value="t")  # different key: kept
    result = replay(b.verified(), RULES)
    assert result.dropped == {mgr_set: result.dropped[mgr_set]}
    assert result.dropped[mgr_set].startswith("conflicts with")
    assert {owner_set, child, topic} <= set(result.order)
    assert dict(result.state.settings) == {"name": "o", "topic": "t"}

    # (b) m1 sets `name`, m2 later builds on it: a late owner `name` on the older parent loses,
    # but a late owner note on that parent is kept
    b, tip, _ = base()
    m1_set = b.add("m1", "setting", tip, key="name", value="m1")
    built_on = b.add("m2", "note", m1_set, n=1)
    late_set = b.add("owner", "setting", tip, key="name", value="late")
    late_note = b.add("owner", "note", tip, n=2)
    result = replay(b.verified(), RULES)
    assert result.dropped[late_set] == f"conflicts with {m1_set}"
    assert {m1_set, built_on, late_note} <= set(result.order)
    assert dict(result.state.settings) == {"name": "m1"}


@pytest.mark.parametrize("op", ["setting", "mode"])
def test_fork_does_not_block_later_same_subject(op):
    b, ids = fork_then_same_subject(op)
    result = replay(b.verified(), RULES)
    assert ids["S2"] in result.order
    assert result.dropped == {ids["S1"]: f"conflicts with {ids['S2']}"}
    assert dict(result.state.settings)["name" if op == "setting" else "mode"] == "2"


def test_rekick_after_rejoin():
    b, ids = rekick_after_rejoin()
    result = replay(b.verified(), RULES)
    assert ids["X1"] in result.order and ids["K2"] in result.order
    assert result.dropped[ids["X0"]].startswith("check:")
    assert "x" not in result.state.members


def test_anchors_that_dont_count():
    # self-anchor: m1's own note on its backdated kick doesn't protect the kick
    b, ids = self_anchored_backdate()
    result = replay(b.verified(), RULES)
    assert ids["L"] in result.dropped and ids["D"] in result.dropped
    assert "b" in result.state.members

    # voided anchor: the owner note that anchored Y is voided by the rotate
    b, ids = voided_anchor()
    result = replay(b.verified(), RULES)
    assert result.dropped[ids["Y"]].startswith("conflicts with")
    assert dict(result.state.settings)["name"] == "x"
    assert result.dropped[ids["T"]] == "voided by a rotate"
    assert ids["R"] in result.order


def test_thief_backdate_after_rotate_is_voided():
    b, ids = thief_backdates_after_rotate()
    result = replay(b.verified(), RULES)
    assert ids["O"] in result.order and ids["R"] in result.order
    for thief_entry in (ids["kick"], ids["promote"]):
        assert result.dropped[thief_entry] == "voided by a rotate"
    assert "b" in result.state.members and "sock" not in result.state.managers


def test_anchored_thief_kick_still_loses_to_the_rotate_parent():
    b, ids = thief_kick_anchored_by_manager()
    result = replay(b.verified(), RULES)
    assert result.dropped[ids["kick"]] == "voided by a rotate"
    assert {ids["O"], ids["R"], ids["seen"]} <= set(result.order)
    assert "b" in result.state.members


class CountingRules(FakeRules):
    """FakeRules that counts `check` calls."""

    calls = 0

    def check(self, state, entry):
        self.calls += 1
        return super().check(state, entry)


def _junk_after_kick():
    """A kicked member's 300 notes hung on a 60-entry owner chain."""
    b, tip, _ = base()
    chain = [b.add("owner", "kick", tip, member="a")]
    for i in range(60):
        chain.append(b.add("owner", "setting", chain[-1], key="name", value=str(i)))
    for i in range(300):
        b.add("a", "note", chain[1 + i % 60], n=i)
    return b


def _junk_before_admission():
    """The rotated-in owner key writes a 60-entry chain; 300 higher-seq entries of the same
    subject hang before its admission (the rotate), so they fail the gate yet never conflict."""
    b, tip, _ = base()
    rotate = b.add("rec", "rotate_owner_key", tip, new_key="new")
    chain = [rotate]
    for i in range(60):
        chain.append(b.add("new", "setting", chain[-1], key="k", value=str(i)))
    for i in range(300):
        b.add("new", "setting", tip, key="k", value=f"junk{i}")
    return b


@pytest.mark.parametrize("build", [_junk_after_kick, _junk_before_admission])
def test_failing_entries_are_not_rechecked_every_round(build):
    b = build()
    rules = CountingRules()
    result = replay(b.verified(), rules)
    assert len([h for h in result.dropped.values() if h.startswith("check:")]) == 300
    assert rules.calls < 2 * len(b.records)  # linear; re-checking every round is ~18,000


def test_parked_entry_is_dropped_as_conflict_not_left_blocking():
    b, ids = parked_conflict_blocks_child()
    result = replay(b.verified(), RULES)
    assert result.dropped[ids["S1"]].startswith("conflicts with")
    assert ids["C"] in result.order and ids["S3"] in result.dropped  # x was kicked


def test_ancestry_by_number_is_ancestry():
    """`is_above` answers from numbers what `above` finds by walking, on a random tree."""
    rng, dag = random.Random(5), DagBuilder()
    hashes = [dag.create("o", "r")]
    for n in range(60):
        hashes.append(dag.add("o", "note", rng.choice(hashes[-9:]), n=n))
    graph = LogGraph(dag.verified())
    for one in hashes:
        assert {h for h in hashes if graph.is_above(h, one)} == graph.above(one)

"""Where a draft is signed (must_follow.py, entry_parent.py), on hand-made logs."""

from types import SimpleNamespace

import pytest
from fakes.fake_rules import DagBuilder
from fakes.rules_script import (
    FAKE_HOOKS,
    M1,
    NODE,
    OWNER,
    RECOVERY,
    A,
    B,
    C,
    defaults,
    recovery_key,
)
from fakes.stub_records import stub_record, stub_verify

from signal_rooms.content import LogView
from signal_rooms.log.order import LogGraph, replay
from signal_rooms.log.rules import RoomRules
from signal_rooms.membership.entry_parent import place_draft
from signal_rooms.membership.must_follow import Unsigned

RULES = RoomRules(FAKE_HOOKS)


def _room(dag: DagBuilder) -> SimpleNamespace:
    """What `place_draft` reads of a room, over the DAG as it is now."""
    stored = {r.hash: r for r in dag.verified()}
    parents = {h: r.body["parent"] for h, r in stored.items()}
    return SimpleNamespace(
        view=LogView(replay(stored.values(), RULES), parents),
        log=SimpleNamespace(hashes=stored.keys, get=stored.get),
    )


def _place(dag: DagBuilder, author: str, op: str, **fields) -> str:
    """Sign as a client does: on the parent `place_draft` picks. Returns the entry's hash."""
    fields = {**defaults(op, 1), **fields}
    root = next(r.hash for r in dag.verified() if r.body["parent"] is None)
    seq = 1 + max((r.body["seq"] for r in dag.verified() if r.author == author), default=0)

    def sign_at(parent: str):
        body = {**fields, "op": op, "room": root, "parent": parent, "seq": seq, "ts": 1}
        return stub_verify(stub_record(author, body))

    placed = place_draft(_room(dag), Unsigned(author, {**fields, "op": op}), sign_at, RULES)
    return dag.add(author, op, placed.record.body["parent"], seq=seq, **fields)


@pytest.mark.parametrize("between", [False, True])
def test_a_kick_undone_by_a_late_deny_never_locks_its_target_out(between):
    """M1 lets B in and kicks B again; the owner, offline, denies the same request."""
    dag = DagBuilder()
    create = dag.add(OWNER, "create", None, name="R", mode="secure", endpoint=NODE,
                     recovery_key=recovery_key(RECOVERY))  # fmt: skip
    code = dag.add(OWNER, "code_create", create, **defaults("code_create", 1))
    for key in (M1, B, C):  # C has no grants
        asked = _place(dag, key, "join_request", via=code)
        _place(dag, OWNER, "override", request=asked)
    _place(dag, OWNER, "promote", member=M1)
    _place(dag, OWNER, "kick", member=B)

    asked = _place(dag, B, "join_request", via=code)
    let_in = _place(dag, M1, "override", request=asked)
    if between:
        _place(dag, C, "device_rebind")
    out = _place(dag, M1, "kick", member=B)
    dag.add(OWNER, "deny", asked, request=asked)  # signed offline: it saw only the request
    assert {let_in, out} <= set(replay(dag.verified(), RULES).dropped)

    again = _place(dag, B, "join_request", via=code)
    _place(dag, OWNER, "override", request=again)
    assert B in replay(dag.verified(), RULES).state.members


def test_a_later_parent_still_sits_on_what_the_draft_depends_on():
    """A leaves while B's request is open on a side branch. Signed on that request, the leave would
    count only as long as the request is placed late."""
    dag = DagBuilder()

    def add(author: str, op: str, parent: str | None, **fields) -> str:
        return dag.add(author, op, parent, **{**defaults(op, 1), **fields})

    create = add(OWNER, "create", None, name="R", mode="secure", endpoint=NODE,
                 recovery_key=recovery_key(RECOVERY))  # fmt: skip
    code = add(OWNER, "code_create", create)
    asked = add(A, "join_request", code, via=code)
    let_in = add(OWNER, "override", asked, request=asked)
    add(B, "join_request", code, via=code)

    room, stored = _room(dag), {r.hash: r for r in dag.verified()}
    fields = defaults("leave", 1)

    def sign_at(parent: str):
        body = {**fields, "op": "leave", "room": create, "parent": parent, "seq": 2, "ts": 1}
        return stub_verify(stub_record(A, body))

    placed = place_draft(room, Unsigned(A, {**fields, "op": "leave"}), sign_at, RULES)
    graph = LogGraph([*stored.values(), placed.record])
    assert graph.is_above(placed.record.hash, let_in)


@pytest.mark.parametrize("kicker", [OWNER, M1])
def test_someone_let_in_by_a_newer_manager_can_be_kicked(kicker):
    """B and C ask at the same time; B is let in, made a manager and lets C in. B's vote must sit on
    B's own admission: beside it, a kick of C could put the vote out, and so was refused."""
    for name in range(6):  # which request is ordered first depends on the hashes
        dag = DagBuilder()
        create = dag.add(OWNER, "create", None, name=f"R{name}", mode="secure", endpoint=NODE,
                         recovery_key=recovery_key(RECOVERY))  # fmt: skip
        code = dag.add(OWNER, "code_create", create, **defaults("code_create", 1))
        _place(dag, OWNER, "override", request=_place(dag, M1, "join_request", via=code))
        base = _place(dag, OWNER, "promote", member=M1)
        fields = {**defaults("join_request", 1), "via": code}
        first, second = (dag.add(key, "join_request", base, **fields) for key in (B, C))
        _place(dag, OWNER, "override", request=first)
        _place(dag, OWNER, "promote", member=B)
        _place(dag, B, "override", request=second)
        _place(dag, kicker, "kick", member=C)
        state = replay(dag.verified(), RULES).state
        assert C not in state.members and B in state.managers

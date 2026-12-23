"""Admin actions signed after a race: a plain member's concurrent entries must not block them."""

import pytest
from fakes.sync_room import new_signer, node_id, signed_entry

from signal_rooms.membership.admin import (
    AdminError,
    change_mode,
    change_setting,
    demote,
    kick,
    leave_room,
    preview,
    promote,
    reconcile_all,
    reinstate,
    set_grant,
    sign_entry,
    transfer,
)

FORKS = 5  # more than the parents the signer tries, so a flood of tips can't hide the right one


def _fork(cluster, name, parent):
    """Plain member `name` signs FORKS device rebinds at `parent`; the last one is the new head."""
    node = cluster[name]
    for i in range(FORKS):
        endpoint = node.signer.node if i == FORKS - 1 else node_id(i + 1)
        record, _ = signed_entry(
            node.signer, cluster.log, parent, 50 + i, "device_rebind", endpoint=endpoint
        )
        node.engine.append_entry(cluster.room_id, record)


@pytest.mark.parametrize("race", ["recovery_commit", "reinstate", "revoke"])
def test_follow_up_lands_after_a_race(make_cluster, deps, race):
    cluster = make_cluster("abcd")
    cluster.settle()
    room, code = cluster.room_id, cluster.log.recovery_code
    owner, manager = deps(cluster, "a"), deps(cluster, "b")
    b, d = cluster["b"].signer.pub, cluster["d"].signer.pub
    promote(owner, room, b)
    cluster.settle()
    fork_at = cluster["c"].room.view.head
    if race == "recovery_commit":
        first = transfer(owner, room, b, True, code)["entry"]
    elif race == "reinstate":
        first = kick(manager, room, d)["entry"]
    else:
        first = set_grant(manager, room, d, "invite", True)["entry"]
    _fork(cluster, "c", fork_at)
    cluster.settle(4)
    view = cluster["a"].room.view
    assert view.is_placed(first) and view.head != first  # C's fork sorted last

    if race == "recovery_commit":
        reconcile_all(manager)  # the new owner's automatic commit
        assert not cluster["b"].room.view.current().recovery_pending
        change_setting(manager, room, "name", "Mine")
    elif race == "reinstate":
        reinstate(owner, room, d)
        assert d in cluster["a"].room.view.current().members
    else:
        set_grant(owner, room, d, "invite", False)
        assert not cluster["a"].room.view.current().grants.get(d)


def _back_as_manager(cluster, owner, member):
    """The owner kicks `member`, takes it back and makes it a manager again."""
    kick(owner, cluster.room_id, member)
    cluster.settle()
    reinstate(owner, cluster.room_id, member)
    promote(owner, cluster.room_id, member)


def test_a_readmitted_manager_can_sign_after_a_race(make_cluster, deps):
    """The fork is older than B's re-admission, and nothing else tells B's draft it needs that."""
    cluster = make_cluster("abcd")
    cluster.settle()
    room, owner, b = cluster.room_id, deps(cluster, "a"), cluster["b"].signer.pub
    promote(owner, room, b)
    cluster.settle()
    fork_at = cluster["c"].room.view.head
    _back_as_manager(cluster, owner, b)
    _fork(cluster, "c", fork_at)
    cluster.settle(4)
    set_grant(deps(cluster, "b"), room, cluster["d"].signer.pub, "invite", True)
    assert cluster["b"].room.view.current().grants[cluster["d"].signer.pub]


def test_an_ex_owner_cannot_undo_the_transfer(make_cluster, deps):
    """At C's old head A is still the owner, so A's kick would land before the transfer."""
    cluster = make_cluster("abcd")
    cluster.settle()
    room, a, b = cluster.room_id, deps(cluster, "a"), cluster["b"].signer.pub
    fork_at = cluster["c"].room.view.head
    transfer(a, room, b, True, cluster.log.recovery_code)
    cluster.settle()
    reconcile_all(deps(cluster, "b"))
    _fork(cluster, "c", fork_at)
    cluster.settle(4)
    words = "a manager can only kick plain members"
    shown = preview(a, room, "kick", {"member": b})
    assert (shown["allowed"], shown["reason"]) == (False, words)
    with pytest.raises(AdminError, match=words):
        kick(a, room, b)
    assert cluster["a"].room.view.current().owner == b


@pytest.mark.parametrize(
    ("kicker", "fork_from"),
    [("b", "before the kick"), ("b", "the reinstate"), ("a", "before the kick")],
)
def test_a_kick_keeps_whom_the_kicked_member_let_in(make_cluster, deps, kicker, fork_from):
    """X, back after a kick, let a newcomer in; a second kick of X must not undo that."""
    cluster = make_cluster("abcd", mode="secure")
    cluster.settle()
    room, a, b = cluster.room_id, deps(cluster, "a"), deps(cluster, "b")
    x, newcomer = cluster["d"].signer.pub, new_signer(77)
    promote(a, room, cluster["b"].signer.pub)
    cluster.settle()
    fork_at = cluster["c"].room.view.head
    kick(b, room, x)
    cluster.settle()
    back = reinstate(a, room, x)["entry"]
    set_grant(a, room, x, "approve_joins", True)
    head, ts = cluster["a"].room.view.head, cluster.log.now + 101
    asked, request = signed_entry(
        newcomer, cluster.log, head, 1, "join_request",
        **cluster.log.request_fields(newcomer, ts=ts),
    )  # fmt: skip
    a.engine.append_entry(room, asked)
    cluster.settle()
    sign_entry(deps(cluster, "d"), room, "override", {"request": request})
    cluster.settle()
    _fork(cluster, "c", fork_at if fork_from == "before the kick" else back)
    cluster.settle(4)
    kick(deps(cluster, kicker), room, x)
    members = cluster[kicker].room.view.current().members
    assert x not in members and newcomer.pub in members


def _late_rebinds(cluster, name, parent):
    """Member `name` signs two rebinds at `parent`, ground so that they sort last."""
    node, seq, made = cluster[name], 1_000, 0
    while made < 2:
        seq += 1
        record, entry = signed_entry(
            node.signer, cluster.log, parent, seq, "device_rebind", endpoint=node.signer.node
        )
        if entry.startswith("ff"):
            node.engine.append_entry(cluster.room_id, record)
            made += 1
    cluster.settle(4)


def _let_in(cluster, deps, newcomer):
    """Everyone approves `newcomer`; returns the join request."""
    room, head = cluster.room_id, cluster["a"].room.view.head
    fields = cluster.log.request_fields(newcomer, ts=cluster.log.now + 101)
    asked, request = signed_entry(newcomer, cluster.log, head, 1, "join_request", **fields)
    cluster["a"].engine.append_entry(room, asked)
    cluster.settle()
    for name in "abcd":
        sign_entry(deps(cluster, name), room, "approve", {"request": request})
        cluster.settle()
    return request


@pytest.mark.parametrize("today", ["a newcomer C let in", "an earlier kick", "a higher mode"])
def test_late_entries_cannot_twist_the_owners_change(make_cluster, deps, today):
    """C's late rebinds sort last, from before the newest change. The owner's next change does
    what it says on every install, and that newest change still stands."""
    cluster = make_cluster("abcd", mode="chat_only")
    cluster.settle()
    room, a, view = cluster.room_id, deps(cluster, "a"), cluster["a"].room.view
    c, d, newcomer = cluster["c"].signer.pub, cluster["d"].signer.pub, new_signer(77)
    fork_at = view.head
    if today == "a newcomer C let in":
        fork_at = _let_in(cluster, deps, newcomer)
    elif today == "an earlier kick":
        kick(a, room, d)
    else:
        change_mode(a, room, "full_trust")
        change_setting(a, room, "name", "Old")
    cluster.settle()
    _late_rebinds(cluster, "c", fork_at)
    before = cluster["a"].room.view.current()
    mode_step = today == "a higher mode"
    done = change_mode(a, room, "read_only_agent") if mode_step else kick(a, room, c)
    assert done["also"] == []
    cluster.settle(4)
    for name in "ab":
        state = cluster[name].room.view.current()
        assert set(state.members) == set(before.members) - (set() if mode_step else {c})
        assert state.kicked == before.kicked | (set() if mode_step else {c})
        assert state.mode == ("read_only_agent" if mode_step else "chat_only")
        assert state.settings == before.settings


def test_a_demoted_manager_cannot_sign_into_the_past(make_cluster, deps):
    """On an older parent the kick would be placed before the demotion, so it isn't moved there."""
    cluster = make_cluster("abcd")
    cluster.settle()
    room, owner, manager = cluster.room_id, deps(cluster, "a"), deps(cluster, "b")
    promote(owner, room, cluster["b"].signer.pub)
    cluster.settle()
    sign_entry(deps(cluster, "c"), room, "device_rebind", {"endpoint": cluster["c"].signer.node})
    cluster.settle()
    demote(owner, room, cluster["b"].signer.pub)
    cluster.settle()
    with pytest.raises(AdminError, match="only the owner or a manager can kick"):
        kick(manager, room, cluster["d"].signer.pub)


@pytest.mark.parametrize("how", ["transfer", "leave"])
def test_a_refused_deny_with_more_on_top_doesnt_undo_the_join_at_a_hand_over(
    make_cluster, deps, how
):
    """A lets someone in while C denies them and carries on. The hand-over must not name what C
    signed on the refused deny: that would count as building on it."""
    cluster, newcomer = make_cluster("abc"), new_signer(9)
    cluster.settle()
    room, log, head = cluster.room_id, cluster.log, cluster["a"].room.view.head

    def add(by, parent, seq, op, **fields):
        record, entry = signed_entry(by, log, parent, seq, op, **fields)
        cluster["a"].engine.append_entry(room, record)
        return entry

    fields = log.request_fields(newcomer, ts=log.now + 101)
    request = add(newcomer, head, 1, "join_request", **fields)
    let_in = add(cluster["a"].signer, request, 50, "override", request=request)
    add(newcomer, let_in, 2, "device_rebind", endpoint=newcomer.node)
    deny = add(cluster["c"].signer, request, 50, "deny", request=request)
    add(cluster["c"].signer, deny, 51, "device_rebind", endpoint=cluster["c"].signer.node)
    view = cluster["a"].room.view
    assert newcomer.pub in view.current().members and not view.is_placed(deny)

    if how == "transfer":
        transfer(deps(cluster, "a"), room, newcomer.pub, False, log.recovery_code)
        assert cluster["a"].room.view.current().owner == newcomer.pub
    else:
        leave_room(deps(cluster, "a"), room, False, log.recovery_code)
    cluster.settle()
    assert newcomer.pub in cluster["b"].room.view.current().members

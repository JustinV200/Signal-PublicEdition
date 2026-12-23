"""Cancelling a join (leave, forget, withdraw) and a request signed but never recorded."""

import threading
import time

import pytest
from fakes.join_steps import EMAIL, approve, confirm, index_status, new_room, pair, stage

from signal_rooms.membership.admin.deps import AdminDeps
from signal_rooms.membership.admin.status import reconcile_all
from signal_rooms.membership.entry_signer import sign_and_append
from signal_rooms.membership.join import (
    Confirmation,
    advance,
    advance_all,
    build_summary,
    confirm_join,
    decline_join,
    join_status,
    make_code,
    vote,
)
from signal_rooms.membership.join.deps import JoinError
from signal_rooms.membership.join.joiner import confirm as confirm_module
from signal_rooms.membership.join.joiner import decline as decline_module
from signal_rooms.membership.join.joiner.record import load_record, save_record
from signal_rooms.store import StoreError, load_room_settings, update_room


def test_decline_while_syncing_leaves_instead_of_forgetting(join_cluster):
    cluster = join_cluster("abc")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])
    pair(cluster, "c", code)
    cluster.clock.now += 1000
    confirm(cluster, "c", room)
    for voter in "ab":
        approve(cluster, voter, room, cluster["c"])
    assert stage(cluster, "c", room) == "syncing"  # the log already counts C in
    assert decline_join(cluster["c"].deps, room) == {"declined": "left"}
    assert index_status(cluster, "c", room) == "removed"
    cluster.settle()
    assert cluster["c"].key not in cluster["a"].engine.rooms.get(room).view.current().members


def test_removed_member_cannot_repair_or_leave_from_a_stale_device(join_cluster):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])
    assert stage(cluster, "b", room) == "joined"
    deps, state_dir = cluster["b"].deps, cluster["b"].install.state_dir
    update_room(state_dir, room, status="removed")  # the admin reconcile after a device rebind
    cluster["b"].engine.rooms.reload()
    with pytest.raises(JoinError, match="already a member"):
        pair(cluster, "b", make_code(cluster["a"].deps, room)["code"])
    # Even a record sitting at the summary with no admitted request of ours never signs a leave.
    record = load_record(state_dir, room)
    repaired = record.with_(
        stage="summary", request=None, earlier_status="removed", pass_sig="A" * 86 + "=="
    )  # a new pairing has a new pass, so the old membership's request isn't adopted
    save_record(state_dir, room, repaired)
    log = cluster["b"].engine.rooms.get(room).log
    before = len(log.hashes())
    assert decline_join(deps, room) == {"declined": "forgotten"}
    assert len(log.hashes()) == before and index_status(cluster, "b", room) == "removed"  # row kept
    cluster.settle()
    assert cluster["b"].key in cluster["a"].engine.rooms.get(room).view.current().members


@pytest.mark.parametrize("choice", ["approve", "deny"])
def test_decline_at_requested_withdraws_until_the_log_settles(join_cluster, choice):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    assert stage(cluster, "b", room) == "requested"
    assert decline_join(cluster["b"].deps, room) == {"declined": "withdrawn"}
    assert (
        index_status(cluster, "b", room) == "pending"
    )  # kept: the request could still be admitted
    # Checking a code never revives the cancelled request (it would be admitted without a Join).
    with pytest.raises(JoinError, match="checking whether they've voted"):
        pair(cluster, "b", make_code(cluster["a"].deps, room)["code"])
    assert join_status(cluster["b"].deps, room)["stage"] == "withdrawn"
    # Only a confirm takes it back, checked like the first one: fresh summary and the tick.
    deps = cluster["b"].deps
    fresh = build_summary(deps, room)["hash"]
    for summary, tick, words in (("00" * 32, True, "changed"), (fresh, False, "I know these")):
        with pytest.raises(JoinError, match=words):
            confirm_join(deps, room, Confirmation(summary, None, False, tick))
    # A lower room mode can't be confirmed onto the higher request: a later raise would admit
    # B above what B just confirmed.
    a = cluster["a"].deps
    for mode in ("secure", "full_trust"):
        sign_and_append(
            a.engine, a.identity, room, "mode_change", {"mode": mode}, int(cluster.clock.now)
        )
        cluster.settle()
        if mode == "secure":
            with pytest.raises(JoinError, match="at Full trust. Wait for the vote"):
                confirm(cluster, "b", room)
            assert join_status(deps, room)["stage"] == "withdrawn"
    assert confirm(cluster, "b", room)["stage"] == "requested"
    assert decline_join(cluster["b"].deps, room) == {"declined": "withdrawn"}
    approve(cluster, "a", room, cluster["b"], choice=choice)
    cluster.settle()
    if choice == "approve":  # admitted: the worker signs our leave, we are never joined
        advance_all(deps)
        cluster.settle()  # B's leave reaches A
        assert index_status(cluster, "b", room) == "removed"
    else:  # denied: pairing again settles the old request and starts from a fresh summary
        pair(cluster, "b", make_code(cluster["a"].deps, room)["code"])
        assert join_status(deps, room)["stage"] == "summary"
    members = cluster["a"].engine.rooms.get(room).view.current().members
    assert cluster["b"].key not in members


def test_decline_races_a_vote_and_the_worker(join_cluster, monkeypatch):
    """A vote and the worker land between decline's read and its save; it still ends left."""
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    deps = cluster["b"].deps
    real = decline_module.request_standing
    worker = threading.Thread(target=advance_all, args=(deps,))

    def stale_standing(*args):
        result = real(*args)  # "pending" ...
        approve(cluster, "a", room, cluster["b"])  # ... but the vote now lands
        worker.start()  # and the worker advances; it must wait for decline's lock
        time.sleep(0.3)
        return result

    monkeypatch.setattr(decline_module, "request_standing", stale_standing)
    assert decline_join(deps, room) == {"declined": "withdrawn"}
    worker.join(10)
    advance_all(deps)  # the worker's next pass, in case it ran first
    assert load_record(cluster["b"].install.state_dir, room).stage == "left"
    assert index_status(cluster, "b", room) == "removed"


def _email(cluster, room):
    return load_room_settings(cluster["b"].install.state_dir, room).sync_email


def _requests(cluster, room):
    return cluster["b"].engine.rooms.get(room).view.current().requests


def _fail(error):
    def raiser(*args, **kwargs):
        raise error

    return raiser


def test_a_failed_email_save_leaves_the_request_recorded(join_cluster, monkeypatch):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    deps = cluster["b"].deps
    monkeypatch.setattr(confirm_module, "update_room_settings", _fail(StoreError("disk full")))
    with pytest.raises(JoinError, match="request was sent, but your email"):
        confirm(cluster, "b", room)
    assert join_status(deps, room)["stage"] == "requested"
    monkeypatch.undo()
    assert confirm(cluster, "b", room)["stage"] == "requested"  # repeating saves the email
    assert _email(cluster, room) == EMAIL
    assert decline_join(deps, room) == {"declined": "withdrawn"}  # not forgotten


@pytest.mark.parametrize("then", ["confirm", "decline", "pair"])
def test_a_request_signed_but_not_recorded_is_adopted(join_cluster, monkeypatch, then):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    deps = cluster["b"].deps
    monkeypatch.setattr(confirm_module, "save_record", _fail(OSError("crash")))
    with pytest.raises(OSError, match="crash"):
        confirm(cluster, "b", room)  # signed at Full trust, then nothing written
    monkeypatch.undo()
    a = cluster["a"].deps
    sign_and_append(
        a.engine, a.identity, room, "mode_change", {"mode": "secure"}, int(cluster.clock.now)
    )
    cluster.settle()
    if then == "confirm":  # no second request at the lower mode beside the first
        with pytest.raises(JoinError, match="at Full trust"):
            confirm(cluster, "b", room)
    elif then == "decline":
        assert decline_join(deps, room) == {"declined": "withdrawn"}
    else:
        with pytest.raises(JoinError, match="already asked"):
            pair(cluster, "b", make_code(a, room)["code"])
    assert len(_requests(cluster, room)) == 1
    assert load_record(cluster["b"].install.state_dir, room).request in _requests(cluster, room)
    if then == "confirm":  # back at the signed mode, confirming goes through with the email
        sign_and_append(
            a.engine, a.identity, room, "mode_change", {"mode": "full_trust"},
            int(cluster.clock.now),
        )  # fmt: skip
        cluster.settle()
        assert confirm(cluster, "b", room)["stage"] == "requested"
        assert _email(cluster, room) == EMAIL


def test_a_request_replaced_by_a_newer_one_can_be_cancelled(join_cluster):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    b, state_dir = cluster["b"].deps, cluster["b"].install.state_dir
    old = load_record(state_dir, room)
    newer = {"endpoint": b.engine.own_node, "name": "B", "summary": "00" * 32, "mode": "secure",
             "via": old.ref, "pass_sig": old.pass_sig}  # fmt: skip
    sign_and_append(b.engine, b.identity, room, "join_request", newer, old.pass_ts)
    for _ in range(2):  # the words survive the stage being written down
        status = advance(b, room)
        assert status["stage"] == "denied" and "newer request" in status["text"]
    assert decline_join(b, room) == {"declined": "forgotten"}


@pytest.mark.parametrize("cancels", [False, True])
def test_a_reinstate_closes_the_request_and_leaves_a_way_out(join_cluster, cancels):
    """B is kicked and asks again; the reinstate lets B in, and the old votes never do."""
    cluster = join_cluster("abc")
    room, code = new_room(cluster)
    for joiner, voters in (("c", "a"), ("b", "ac")):
        pair(cluster, joiner, code)
        confirm(cluster, joiner, room)
        for voter in voters:
            approve(cluster, voter, room, cluster[joiner])
        assert stage(cluster, joiner, room) == "joined"
    a, b, key = cluster["a"].deps, cluster["b"].deps, cluster["b"].key

    def admin(op, **fields):
        body = {"member": key, **fields}
        sign_and_append(a.engine, a.identity, room, op, body, int(cluster.clock.now))
        cluster.settle()

    b_admin = AdminDeps(b.identity, b.state_dir, b.rooms_home, b.engine)
    admin("kick", last_aseq=None, last_item=None)
    reconcile_all(b_admin)
    pair(cluster, "b", make_code(a, room)["code"])
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])  # C hasn't voted
    request = load_record(b.state_dir, room).request
    if cancels:
        assert decline_join(b, room) == {"declined": "withdrawn"}
    admin("reinstate", endpoint=cluster["b"].node)
    if cancels:
        with pytest.raises(JoinError, match="already a member of this room"):
            confirm(cluster, "b", room)
    else:
        status = advance(b, room)
        assert status["stage"] == "denied"
        assert "became a member of this room without this request" in status["text"]
        assert decline_join(b, room) == {"declined": "forgotten"}
    reconcile_all(b_admin)
    assert index_status(cluster, "b", room) == "member"
    with pytest.raises(JoinError, match="already in this room"):
        pair(cluster, "b", make_code(a, room)["code"])
    admin("kick", last_aseq=None, last_item=None)
    with pytest.raises(JoinError):  # C's late vote on the request from before the reinstate
        vote(cluster["c"].deps, room, request, "approve")
    assert key not in cluster["a"].engine.rooms.get(room).view.current().members

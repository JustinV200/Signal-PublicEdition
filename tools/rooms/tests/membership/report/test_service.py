"""Reports over the fake network: nothing before joining, refresh timing, receiver rules."""

import copy

import pytest
from fakes.join_steps import approve, confirm, new_room, pair

from signal_rooms.membership.admin import AdminDeps, kick
from signal_rooms.membership.join import advance
from signal_rooms.membership.report import ReportError, ReportService, service
from signal_rooms.membership.report.build import RoomSharing, build_report
from signal_rooms.membership.report.ledger import SendLedger
from signal_rooms.membership.report.optin import OptIn, save_opt_in
from signal_rooms.membership.report.sharing import membership_of
from signal_rooms.sync import Peer, PeerKind, Sender


def test_nothing_sent_before_joined(join_cluster, facts, steps):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    services, sent = steps.services_for(cluster, facts)
    pair(cluster, "b", code)
    services["b"].tick()  # pairing and summary
    confirm(cluster, "b", room)
    cluster.settle()
    services["b"].tick()  # requested
    assert (
        steps.report_from(services["a"], cluster, room, "b") is None
        and steps.reports_sent(sent["b"]) == 0
    )
    approve(cluster, "a", room, cluster["b"])
    cluster.settle()
    advance(cluster["b"].deps, room)
    cluster.settle()
    services["b"].tick()
    assert steps.report_from(services["a"], cluster, room, "b")["computer"]["cpu"] == "Test CPU"


def test_nothing_sent_while_confirming_again(join_cluster, facts, steps):
    cluster = join_cluster("abcd")
    room, code = new_room(cluster)
    services, sent = steps.services_for(cluster, facts)
    steps.join(cluster, room, code, "b", "a")
    for name in "cd":  # both see {A, B}
        pair(cluster, name, code)
        confirm(cluster, name, room)
    for joiner in "dc":  # D is admitted before C, so C has to look again
        for voter in "ab":
            approve(cluster, voter, room, cluster[joiner])
    cluster.settle()
    assert advance(cluster["c"].deps, room)["stage"] == "confirm_again"
    cluster.settle()
    services["c"].tick()
    assert steps.reports_sent(sent["c"]) == 0
    assert steps.report_from(services["a"], cluster, room, "c") is None


def test_change_waits_an_hour_but_ticks_do_not(join_cluster, facts, steps, monkeypatch):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    disk = copy.deepcopy(facts)
    services, sent = steps.services_for(cluster, facts)
    state_b = cluster["b"].install.state_dir
    b = ReportService(lambda: cluster["b"].deps, state_b, lambda _: disk, steps.inline)
    steps.join(cluster, room, code, "b", "a")
    b.tick()
    cluster.clock.now += 121
    b.tick()  # the first report's repeat
    start = cluster.clock.now
    disk["computer"] = {**disk["computer"], "disk_free_gb": 100}
    b._collector._collected_at = 0.0  # collect again now; the send slot is under test
    cluster.clock.now = start + 30 * 60
    b.tick()
    assert steps.report_from(services["a"], cluster, room, "b")["computer"]["disk_free_gb"] == 500
    cluster.clock.now = start + 61 * 60
    b.tick()
    assert steps.report_from(services["a"], cluster, room, "b")["computer"]["disk_free_gb"] == 100
    for ticked, shown in ((["information"], {"information": "hello"}), ([], {})):
        cluster.clock.now += 61  # past the receiver's one-per-minute limit
        b.save_opt_in(room, {"ticked": ticked, "information": "hello"})
        b.tick()
        assert steps.report_from(services["a"], cluster, room, "b")["opt_in"] == shown
    # A peer who drops out of the send list is sent at once on coming back.
    before = steps.reports_sent(sent["b"])
    with monkeypatch.context() as patch:
        patch.setattr(cluster["b"].engine, "targets", lambda _: [])
        b.tick()
    b.tick()
    assert steps.reports_sent(sent["b"]) == before + 1


def test_receiver_binds_and_limits(join_cluster, facts, steps):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    services, _ = steps.services_for(cluster, facts)
    steps.join(cluster, room, code, "b", "a")
    a, key = services["a"], cluster["b"].key
    sender = Sender(cluster["b"].node, key, PeerKind.MEMBER, None, room)
    report = build_report(facts, OptIn(), RoomSharing(None))
    a.handle(report, sender)
    with pytest.raises(ValueError, match="too soon"):
        a.handle({**report, "skills": []}, sender)
    assert steps.report_from(a, cluster, room, "b")["skills"] == ["council"]
    a.tick()
    stored = cluster["a"].install.state_dir / "rooms" / room / "reports" / f"{key}.json"
    assert stored.is_file()
    owner = cluster["a"].engine.rooms.get(room)
    deps = cluster["a"].deps
    admin = AdminDeps(deps.identity, deps.state_dir, deps.rooms_home, deps.engine)
    kick(admin, room, key)
    assert key not in owner.view.current().members
    a.tick()
    assert steps.report_from(a, cluster, room, "b") is None and not stored.exists()


def test_an_untick_gets_through_oversized_facts(join_cluster, facts, steps):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    facts["skills"] = [f"{i:03}" + "\U0001f600" * 125 for i in range(256)]  # over 64 KiB alone
    services, _ = steps.services_for(cluster, facts)
    steps.join(cluster, room, code, "b", "a")
    b = services["b"]
    b.tick()
    for ticked, shown in ((["information"], {"information": "hello"}), ([], {})):
        cluster.clock.now += 61
        b.save_opt_in(room, {"ticked": ticked, "information": "hello"})
        b.tick()
        report = steps.report_from(services["a"], cluster, room, "b")
        assert report["opt_in"] == shown and 0 < len(report["skills"]) < 256
    huge = [{"name": "\U0001f600" * 80, "about": "\U0001f600" * 200}] * 64
    with pytest.raises(ReportError, match="too much"):
        b.save_opt_in(room, {"ticked": ["scripts"], "scripts": huge})
    with pytest.raises(ReportError, match="Unicode"):  # even though it shares less
        b.save_opt_in(room, {"information": "x\ud83d"})
    # Content saved earlier no longer fits: sharing less of it is still allowed.
    cluster.clock.now += 61
    b.save_opt_in(room, {"ticked": ["information"]})
    b.tick()
    saved = OptIn(frozenset({"information", "scripts"}), (), "hello", tuple(huge))
    membership = membership_of(cluster["b"].engine.rooms.get(room))
    save_opt_in(cluster["b"].install.state_dir, room, saved, membership)
    cluster.clock.now += 61
    b.save_opt_in(room, {"ticked": ["scripts"]})
    b.tick()
    assert steps.report_from(services["a"], cluster, room, "b")["opt_in"] == {}


def test_a_clock_set_back_holds_nothing_up(join_cluster, facts, steps):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    disk = copy.deepcopy(facts)
    services, _ = steps.services_for(cluster, facts)
    b = ReportService(
        lambda: cluster["b"].deps,
        cluster["b"].install.state_dir,
        lambda _: copy.deepcopy(disk),
        steps.inline,
    )
    steps.join(cluster, room, code, "b", "a")
    b.save_opt_in(room, {"ticked": ["information"], "information": "hello"})
    b.tick()
    # A day back each time: first with an untick, then with only a fact changed.
    for free, ticked in ((100, []), (50, [])):
        cluster.clock.now -= 24 * 3600
        disk["computer"]["disk_free_gb"] = free
        b.save_opt_in(room, {"ticked": ticked})
        b.tick()
        report = steps.report_from(services["a"], cluster, room, "b")
        assert report["opt_in"] == {} and report["computer"]["disk_free_gb"] == free
    ledger = SendLedger()  # a retry wait must not be sat out either
    ledger.failed((room, "node"), "m", "b", cluster.clock.now)
    assert ledger.is_due((room, "node"), "b", cluster.clock.now - 24 * 3600)


def test_a_member_kicked_during_the_pass_gets_nothing(join_cluster, facts, steps, monkeypatch):
    cluster = join_cluster("abc")
    room, code = new_room(cluster)
    services, _ = steps.services_for(cluster, facts)
    steps.join(cluster, room, code, "b", "a")
    steps.join(cluster, room, code, "c", "ab")
    opened = cluster["b"].engine.rooms.get(room)
    called = []

    def send(deps, node, *_):
        """While this one blocks, everyone else in the pass is kicked."""
        called.append(node)
        for peer in list(opened.peers.values()):
            if peer.node != node:
                opened.peers[peer.node] = Peer(peer.node, peer.key, PeerKind.KICKED)

    monkeypatch.setattr(service, "call_rpc", send)
    services["b"].tick()
    assert len(called) == 1


def test_a_silent_peer_is_tried_less_and_less():
    ledger, peer, now = SendLedger(), ("room", "node"), 1000.0
    for wait in (60, 120, 240, 480, 960, 1920, 3600, 3600):
        ledger.failed(peer, "m", "h", now)
        assert not ledger.is_due(peer, "h", now + wait - 1)
        now += wait
        assert ledger.is_due(peer, "h", now)
    ledger.failed(peer, "m", "h", now)
    # An untick waits only the first retry wait, and its own failures double from there.
    assert not ledger.is_due(peer, "unticked", now + 59)
    assert ledger.is_due(peer, "unticked", now + 60)
    ledger.failed(peer, "m", "unticked", now)
    assert ledger.is_due(peer, "unticked", now + 60)
    for reset in (lambda: ledger.sent(peer, "m", "h", now), lambda: ledger.keep_only("room", {})):
        ledger.failed(peer, "m", "h", now)  # something to undo
        ledger.failed(peer, "m", "h", now)
        reset()
        ledger.failed(peer, "m", "h", now)
        assert ledger.is_due(peer, "h", now + 60)

"""What goes when a membership ends, on a real log (test_invariant.py has the long histories)."""

import json
import threading
from pathlib import Path

import pytest
from fakes.join_steps import approve, confirm, new_room, pair

from signal_rooms.membership.admin import AdminDeps, kick, leave_room, reinstate
from signal_rooms.membership.join import advance, decline_join, make_code
from signal_rooms.membership.report import (
    ReportError,
    ReportService,
    optin,
    received,
    service,
)
from signal_rooms.membership.report.build import RoomSharing, build_report
from signal_rooms.membership.report.cleanup import forget_gone
from signal_rooms.membership.report.ledger import SendLedger
from signal_rooms.membership.report.optin import OptIn
from signal_rooms.membership.report.received import ReceivedReports
from signal_rooms.store import update_room


def _admin(node) -> AdminDeps:
    deps = node.deps
    return AdminDeps(deps.identity, deps.state_dir, deps.rooms_home, deps.engine)


def test_a_gone_room_takes_its_ticks_and_reports_with_it(join_cluster, facts, steps):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    services, _ = steps.services_for(cluster, facts)
    steps.join(cluster, room, code, "b", "a")
    b = services["b"]
    b.save_opt_in(room, {"ticked": ["information"], "information": "hello"})
    services["a"].tick()
    b.tick()
    folder = cluster["b"].install.state_dir / "rooms" / room
    kept = [folder / "report_optin.json", folder / "reports" / f"{cluster['a'].key}.json"]
    assert all(path.is_file() for path in kept)
    update_room(cluster["b"].install.state_dir, room, status="removed")
    b.tick()
    assert not any(path.exists() for path in kept)


@pytest.mark.parametrize("how", ["leave", "leave and tick while out", "kick"])
def test_a_rejoin_starts_with_nothing(join_cluster, facts, steps, how):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    services, _ = steps.services_for(cluster, facts)
    release, threads = threading.Event(), []

    def start(job):
        threads.append(threading.Thread(target=job, daemon=True))
        threads[-1].start()

    def slow(_):
        release.wait(30)
        return facts

    deps = cluster["b"].deps
    b = ReportService(lambda: deps, deps.state_dir, slow, start)
    steps.join(cluster, room, code, "b", "a")
    services["a"].tick()
    b.save_opt_in(room, {"ticked": ["information"], "information": "secret"})
    b.tick()  # the collection is still running
    if how == "kick":
        kick(_admin(cluster["a"]), room, cluster["b"].key)
    else:
        leave_room(_admin(cluster["b"]), room, delete_copy=False)
    cluster.settle()
    if how == "leave and tick while out":
        b.tick()  # must not wait for the collection
        assert not (deps.state_dir / "rooms" / room / "report_optin.json").exists()
    if how == "kick":
        reinstate(_admin(cluster["a"]), room, cluster["b"].key)
        cluster.settle()
    else:
        steps.join(cluster, room, make_code(cluster["a"].deps, room)["code"], "b", "a")
    assert b.mine(room)["report"] is None  # still collecting
    assert b.mine(room)["opt_in"]["ticked"] == []
    release.set()
    for thread in threads:
        thread.join(10)
    b.tick()
    assert steps.report_from(services["a"], cluster, room, "b")["opt_in"] == {}


def test_a_save_belongs_to_the_membership_it_began_in(join_cluster, facts, steps, monkeypatch):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    services, _ = steps.services_for(cluster, facts)
    steps.join(cluster, room, code, "b", "a")
    b, deps = services["b"], cluster["b"].deps
    b.save_opt_in(room, {"ticked": ["information"], "information": "secret"})
    with monkeypatch.context() as patch:
        patch.setattr(deps.engine.rooms, "get", lambda _: None)  # its log isn't loaded
        with pytest.raises(ReportError, match="isn't ready"):
            b.save_opt_in(room, {"files": []})

    def leave_meanwhile(*_):
        leave_room(_admin(cluster["b"]), room, delete_copy=False)
        return False

    with monkeypatch.context() as patch:
        patch.setattr(service, "too_big", leave_meanwhile)
        b.save_opt_in(room, {"files": []})
    cluster.settle()
    steps.join(cluster, room, make_code(cluster["a"].deps, room)["code"], "b", "a")
    assert b.mine(room)["opt_in"]["ticked"] == []


def test_a_declined_request_takes_its_ticks_with_it(join_cluster, facts, steps):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    services, _ = steps.services_for(cluster, facts)
    b = services["b"]
    pair(cluster, "b", code)
    b.save_opt_in(room, {"ticked": ["information"], "information": "secret"})
    confirm(cluster, "b", room)
    cluster.settle()
    assert decline_join(cluster["b"].deps, room) == {"declined": "withdrawn"}
    b.tick()
    assert b.mine(room)["opt_in"] == OptIn().to_json()
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])
    advance(cluster["b"].deps, room)
    cluster.settle()
    b.tick()
    assert steps.report_from(services["a"], cluster, room, "b")["opt_in"] == {}


@pytest.mark.parametrize("broken", ["its file", "its reports"])
def test_one_stuck_room_does_not_stop_the_cleanup(tmp_path, monkeypatch, broken):
    rooms = [tmp_path / "rooms" / (pair_of * 32) for pair_of in ("aa", "bb")]
    for folder in rooms:  # neither is in the index, so both are gone
        folder.mkdir(parents=True)
        (folder / optin.FILE_NAME).write_text("{}")
    real = Path.unlink

    def unlink(path, **kwargs):
        if path.parent == rooms[0]:
            raise PermissionError("locked")
        real(path, **kwargs)

    received = ReceivedReports(tmp_path, lambda: 0.0)
    drop = received.drop_room

    def drop_room(room_id):
        if room_id == rooms[0].name:
            raise OSError("unreadable")
        drop(room_id)

    if broken == "its file":
        monkeypatch.setattr(Path, "unlink", unlink)
    else:
        monkeypatch.setattr(received, "drop_room", drop_room)
    forget_gone(tmp_path, received, SendLedger())
    assert [(folder / optin.FILE_NAME).exists() for folder in rooms] == [True, False]


def test_unreadable_choices_are_refused(join_cluster, facts, steps, monkeypatch):
    cluster = join_cluster("a")
    room, _ = new_room(cluster)
    services, _ = steps.services_for(cluster, facts)
    a = services["a"]
    a.save_opt_in(room, {"information": "kept"})
    path = cluster["a"].install.state_dir / "rooms" / room / optin.FILE_NAME
    before = path.read_bytes()

    def locked(_):
        raise PermissionError("locked")

    monkeypatch.setattr(optin, "read_text", locked)
    with pytest.raises(ReportError, match="so nothing was changed"):
        a.save_opt_in(room, {"files": []})
    with pytest.raises(ReportError) as refused:
        a.mine(room)  # not shown as "nothing ticked"
    assert str(refused.value) == optin.UNREADABLE
    assert path.read_bytes() == before


def test_unreadable_ticks_send_nothing_ticked(join_cluster, facts, steps, monkeypatch):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    services, _ = steps.services_for(cluster, facts)
    steps.join(cluster, room, code, "b", "a")
    b = services["b"]
    b.save_opt_in(room, {"ticked": ["information"], "information": "hello"})

    def locked(_):
        raise PermissionError("locked")

    monkeypatch.setattr(optin, "read_text", locked)
    b.tick()
    assert steps.report_from(services["a"], cluster, room, "b")["opt_in"] == {}


def test_a_report_file_locked_at_first_read_is_kept(tmp_path, facts, monkeypatch):
    room, key = "ab" * 32, "cd" * 32
    path = tmp_path / "rooms" / room / "reports" / f"{key}.json"
    path.parent.mkdir(parents=True)
    report = build_report(facts, OptIn(), RoomSharing(None))
    path.write_text(json.dumps({"at": 1, "report": report, "membership": "m"}))
    store = ReceivedReports(tmp_path, lambda: 0.0)

    def locked(_):
        raise PermissionError("locked")

    with monkeypatch.context() as patch:
        patch.setattr(received, "read_text", locked)
        assert store.for_room(room) == {}
        store.flush()
    assert path.is_file() and store.for_room(room)[key]["report"] == report


def test_a_report_accepted_during_a_cleanup_stays(tmp_path):
    room, now = "ab" * 32, [1000.0]
    store = ReceivedReports(tmp_path, lambda: now[0])
    keys = ("aa" * 32, "bb" * 32)
    store.accept(room, keys[0], {}, "old")

    def rejoin(_):
        """The log moves on, and both reports of the new membership arrive."""
        for key in keys:
            store.accept(room, key, {}, "new")  # not "too soon": the old one counts for nothing
        return "new"

    store.drop_stale(room, rejoin)
    assert {e["membership"] for e in store.for_room(room).values()} == {"new"}
    assert set(store.for_room(room)) == set(keys)

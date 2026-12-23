"""WIP bundles between two or three installs: offer, store, conflict, rebuild, kick, triggers."""

import shutil
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from signal_rooms.choices import Agreement, agreed
from signal_rooms.code.bundle.model import CHUNK_METHOD
from signal_rooms.code.bundle.transfer import outgoing
from signal_rooms.code.bundle.transfer import service as wip_service
from signal_rooms.code.bundle.transfer.jobs import RebuildJob
from signal_rooms.code.bundle.transfer.link import TransferError, rpc
from signal_rooms.code.intents import start_fields
from signal_rooms.code.repos import LinkTarget, links, set_rules
from signal_rooms.code.snapshot import wip_ref
from signal_rooms.store import RoomEntry, add_room

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


def _peer_ref(fingerprint: str) -> str:
    return f"refs/signal/peers/{fingerprint}/wip"


def _refs(clone, prefix: str) -> list[str]:
    """The ref names under `prefix` in the clone."""
    lines = clone.git("for-each-ref", "--format=%(refname)", prefix).splitlines()
    return [line for line in lines if line]


def test_offer_rebuild_and_conflict(world, tmp_path, monkeypatch):
    monkeypatch.setattr("signal_rooms.code.bundle.transfer.link.CHUNK_BYTES", 97)  # many chunks
    w = world("ab")
    a, b, sa, sb = w.clone["a"], w.clone["b"], w.svc["a"], w.svc["b"]
    key = (w.cluster.room_id, w.repo["a"].id)
    s0 = a.git("rev-parse", "origin/main")

    b.write("app.py", "B1\nline2\nline3\n")
    sb.run_once(0)  # B snapshots and offers to A
    a.write("app.py", "A1\nline2\nline3\n")
    sa.run_once(0)  # A takes B's offer, snapshots, offers back
    before = b.state(skip="refs/signal/")
    sb.run_once(1)  # B pulls A's bundle and stores it

    assert b.git("rev-parse", _peer_ref(w.fp["a"])) == a.git("rev-parse", wip_ref(w.fp["a"]))
    warnings = sb.warnings()[key]
    assert [(x.other, x.shared) for x in warnings] == [(w.fp["a"], ("app.py",))]
    assert b.state(skip="refs/signal/") == before

    # A pushes a new main S1; B can't fetch it, so it asks A to rebuild on its own base.
    a.write("README.md", "v2\n")
    a.git("add", "README.md")
    a.git("commit", "-qm", "s1")
    a.git("push", "-q", "origin", "HEAD:main")
    b.git("remote", "set-url", "origin", str(tmp_path / "gone.git"))
    a.write("app.py", "A2\nline2\nline3\n")
    for service, now in ((sa, 62), (sb, 63), (sa, 64), (sb, 65)):  # stores are 60 s apart
        service.run_once(now)

    peer = b.git("rev-parse", _peer_ref(w.fp["a"]))
    assert b.git("rev-list", "--parents", "-n1", peer).split()[1:] == [s0]
    own = a.git("rev-parse", wip_ref(w.fp["a"]))
    assert a.git("rev-list", "--parents", "-n1", own).split()[1:] == [a.git("rev-parse", "HEAD")]

    # Edit again on the same base: B must ask again and keep up, not hold the old WIP.
    a.write("app.py", "A3\nline2\nline3\n")
    sa.nudge(w.cluster.room_id)
    for service, now in ((sa, 130), (sb, 131), (sa, 132), (sb, 133)):
        service.run_once(now)
    peer = b.git("rev-parse", _peer_ref(w.fp["a"]))
    assert b.git("show", f"{peer}:app.py").startswith("A3")
    assert b.git("rev-list", "--parents", "-n1", peer).split()[1:] == [s0]

    # B drops an offer that comes within 60 s of its last store; A offers again on its next
    # snapshot attempt, so B still catches up (the rebuild pair is needed: B lacks S1).
    a.write("app.py", "A4\nline2\nline3\n")
    sa.nudge(w.cluster.room_id)
    sa.run_once(140)
    sb.run_once(141)
    assert b.git("show", f"{b.git('rev-parse', _peer_ref(w.fp['a']))}:app.py").startswith("A3")
    for service, now in ((sa, 320), (sb, 321), (sa, 322), (sb, 323)):
        service.run_once(now)
    peer = b.git("rev-parse", _peer_ref(w.fp["a"]))
    assert b.git("show", f"{peer}:app.py").startswith("A4")

    # A's rebuild offer is lost once (its second send fails); B asks again a minute later and
    # catches up on A's next forced re-offer.
    sends = []
    real_send = sa._outbox._send

    def flaky(room_id, node, offer):
        sends.append(offer.commit)
        return len(sends) != 2 and real_send(room_id, node, offer)

    monkeypatch.setattr(sa._outbox, "_send", flaky)
    a.write("app.py", "A5\nline2\nline3\n")
    sa.nudge(w.cluster.room_id)
    for service, now in ((sa, 400), (sb, 401), (sa, 402), (sb, 403)):
        service.run_once(now)
    assert b.git("show", f"{b.git('rev-parse', _peer_ref(w.fp['a']))}:app.py").startswith("A4")
    sa.nudge(w.cluster.room_id)
    for service, now in ((sa, 470), (sb, 471), (sa, 472), (sb, 473)):
        service.run_once(now)
    peer = b.git("rev-parse", _peer_ref(w.fp["a"]))
    assert b.git("show", f"{peer}:app.py").startswith("A5")


def test_mode_and_kick_drop_wip(world):
    secure = world("ab", mode="secure")
    secure.clone["a"].write("app.py", "A\n")
    secure.svc["a"].run_once(0)
    secure.svc["b"].run_once(1)
    assert _refs(secure.clone["a"], "refs/signal/") == []  # nothing is built or taken
    assert _refs(secure.clone["b"], "refs/signal/") == []

    w = world("abc")
    a, cluster = w.clone["a"], w.cluster
    for name in "bc":
        w.clone[name].write("app.py", f"{name}\nline2\nline3\n")
        w.svc[name].run_once(0)
    w.svc["a"].run_once(0)
    held = {_peer_ref(w.fp["b"]), _peer_ref(w.fp["c"])}
    assert set(_refs(a, "refs/signal/peers/")) == held

    cluster.log.kick(cluster["a"].signer, cluster["b"].signer)
    cluster.feed("a")
    w.svc["a"].run_once(31)  # the prune round is due 30 s after the first one

    assert _refs(a, "refs/signal/peers/") == [_peer_ref(w.fp["c"])]
    w.clone["b"].write("app.py", "b again\nline2\nline3\n")
    w.svc["b"].run_once(40)  # B still thinks it is a member: A refuses its offer
    w.svc["a"].run_once(41)
    assert _refs(a, "refs/signal/peers/") == [_peer_ref(w.fp["c"])]


@pytest.mark.parametrize("linked_there", [False, True])
def test_a_room_with_a_missing_folder_only_holds_back_its_own_clones(world, tmp_path, linked_there):
    w = world("ab")
    a, cluster = w.clone["a"], w.cluster
    w.clone["b"].write("app.py", "b\nline2\nline3\n")
    w.svc["b"].run_once(0)
    w.svc["a"].run_once(0)
    state, gone = cluster["a"].install.state_dir, "ab" * 32
    add_room(state, RoomEntry(gone, "Old", str(tmp_path / "gone"), "removed", 1))
    if linked_there:
        links.save_links(state, gone, links.load_links_file(state, cluster.room_id))
    cluster["a"].engine.rooms.reload()

    cluster.log.kick(cluster["a"].signer, cluster["b"].signer)
    cluster.feed("a")
    w.svc["a"].run_once(31)

    kept = [_peer_ref(w.fp["b"])] if linked_there else []
    assert _refs(a, "refs/signal/peers/") == kept


@pytest.mark.parametrize("trigger", ["interval", "intent", "push", "none"])
def test_snapshot_triggers(world, trigger):
    w = world("ab")
    a, service, cluster = w.clone["a"], w.svc["a"], w.cluster
    service.run_once(0)  # the first sight only records intents and remote refs
    a.write("app.py", "edited\nline2\nline3\n")
    later = 10
    if trigger == "interval":
        later = 180
    elif trigger == "intent":
        fields = start_fields(w.repo["a"].id, "main", ["app.py"], "task")
        cluster.post("a", item_type="intent", **fields)
    elif trigger == "push":
        Path(a.path / "other.txt").write_text("o\n")
        a.git("add", "other.txt")
        a.git("commit", "-qm", "other")
        a.git("push", "-q", "origin", "HEAD:main")

    service.run_once(later)

    built = _refs(a, "refs/signal/wip/") != []
    assert built == (trigger != "none")


def test_a_reset_seen_while_the_room_is_closed_stays(world, monkeypatch):
    w = world("ab")
    a, sa, room, repo = w.clone["a"], w.svc["a"], w.cluster.room_id, w.repo["a"].id
    x, y = Agreement("a" * 64, "b" * 64), Agreement("a" * 64, "c" * 64)
    now = SimpleNamespace(agreement=x, open=True)
    monkeypatch.setattr(wip_service, "agreed", lambda *_: nullcontext(now.agreement))
    monkeypatch.setattr(wip_service, "wip_open", lambda _: now.open)
    set_rules(LinkTarget(sa.state_dir, room, x), repo, {"shared": True})
    a.write("app.py", "A\n")
    sa.run_once(0)
    assert sa.linked(room, repo).rules.shared and sa._outbox._offered

    now.agreement, now.open = y, False  # lowered, and the room is closed to us
    sa.run_once(1)
    now.agreement, now.open = x, True  # the lowering is voided
    sent = []
    monkeypatch.setattr(sa._outbox, "_send", lambda *args: sent.append(args) or True)
    sa.nudge(room)
    sa.run_once(200)

    assert not sa.linked(room, repo).rules.shared and sent == []


def test_nothing_cached_goes_out_once_sharing_is_off(world, monkeypatch):
    w = world("ab")
    a, sa, room, repo = w.clone["a"], w.svc["a"], w.cluster.room_id, w.repo["a"].id
    a.write("app.py", "unpushed\n")
    sa.run_once(0)
    offer = sa._outbox._offers[(room, repo)].offer
    node_a = w.cluster["a"].install.link.node_id
    ask = {"repo": repo, "commit": offer.commit, "offset": 0, "length": 64}

    def fetch() -> dict:
        link = w.cluster["b"].engine.link()
        return rpc(link, node_a, room, CHUNK_METHOD, ask, 5000)

    assert fetch()["data"]
    set_rules(LinkTarget(sa.state_dir, room, None), repo, {"shared": False})
    sa._outbox._offered.clear()  # as for a member who only now came online
    sent = []
    monkeypatch.setattr(sa._outbox, "_send", lambda *args: sent.append(args) or True)
    sa.run_once(2)

    assert sent == []
    with pytest.raises(TransferError, match="no such bundle"):
        fetch()


def _rules(w, name: str, changes: dict) -> None:
    service = w.svc[name]
    with agreed(service.engine, w.cluster.room_id) as agreement:
        target = LinkTarget(service.state_dir, w.cluster.room_id, agreement)
        set_rules(target, w.repo[name].id, changes)


def _rebuild_for_a(w) -> RebuildJob:
    """A asks B for its work on the base A holds."""
    a = w.cluster["a"]
    base = w.clone["b"].git("rev-parse", "origin/main")
    node = a.install.link.node_id
    return RebuildJob(w.cluster.room_id, node, a.signer.pub, w.repo["b"].id, base)


@pytest.mark.parametrize("change", ["exclude", "rejoin"])
def test_a_bundle_made_under_old_rules_never_leaves_again(world, monkeypatch, change):
    w = world("ab")
    b, sb, room, repo = w.clone["b"], w.svc["b"], w.cluster.room_id, w.repo["b"].id
    b.write("secret.py", "S\n")
    sb.run_once(0)
    sb.enqueue(("r",), _rebuild_for_a(w))
    sb.run_once(1)
    offers = [sb._outbox._offers[(room, repo)], *sb._outbox._rebuilds.values()]
    old = {cached.offer.commit for cached in offers}
    node_b = w.cluster["b"].install.link.node_id

    def fetch(commit: str) -> dict:
        ask = {"repo": repo, "commit": commit, "offset": 0, "length": 64}
        return rpc(w.cluster["a"].engine.link(), node_b, room, CHUNK_METHOD, ask, 5000)

    assert len(offers) == 2 and all(fetch(commit)["data"] for commit in old)
    if change == "exclude":
        _rules(w, "b", {"exclude": ["secret.py"]})
    else:  # kicked and back, then shared again before the service has looked
        a, me = w.cluster["a"].signer, w.cluster["b"].signer
        w.cluster.log.kick(a, me)
        w.cluster.log.add(a, "reinstate", member=me.pub)
        w.cluster.log.add(me, "device_rebind", endpoint=me.node)
        w.cluster.feed("a")
        w.cluster.feed("b")
        w.cluster.settle()
        _rules(w, "b", {"shared": True})

    for commit in old:
        with pytest.raises(TransferError, match="no such bundle"):
            fetch(commit)
    sent = []
    monkeypatch.setattr(sb._outbox, "_send", lambda *args: sent.append(args) or True)
    sb._outbox._offered.clear()  # as for a member who only now came online
    sb.run_once(2)
    assert sent == [] and not sb._outbox._offers and not sb._outbox._rebuilds


@pytest.mark.parametrize("path", ["snapshot", "rebuild"])
def test_a_bundle_whose_rules_changed_while_it_was_made_is_not_sent(world, monkeypatch, path):
    w = world("ab")
    sb = w.svc["b"]
    w.clone["b"].write("secret.py", "S\n")
    if path == "rebuild":
        sb.run_once(0)
    sent = []
    monkeypatch.setattr(sb._outbox, "_send", lambda *args: sent.append(args) or True)
    real = outgoing.create_bundle

    def exclude_meanwhile(*args):
        offer = real(*args)
        _rules(w, "b", {"exclude": ["secret.py"]})
        return offer

    monkeypatch.setattr(outgoing, "create_bundle", exclude_meanwhile)
    if path == "rebuild":
        sb.enqueue(("r",), _rebuild_for_a(w))
    sb.run_once(1)
    assert sent == []

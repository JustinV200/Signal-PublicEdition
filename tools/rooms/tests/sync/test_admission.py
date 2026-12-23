"""The sidecar takes at most MAX_ADMITTED nodes; a crowded room mustn't crowd out the others."""

from types import SimpleNamespace

from fakes.sync_room import RoomLog, new_signer, register

from signal_rooms.sync import peers as sync_peers
from signal_rooms.sync.peers import MAX_ADMITTED, Peer, PeerKind, admission
from signal_rooms.sync.rooms import OpenRoom


def room(room_id: str, *, status: str = "member", **counts: int) -> SimpleNamespace:
    """A room with `counts[kind]` nodes of each kind, named `<room>-<kind>-<n>`."""
    nodes = [(f"{room_id}-{kind}-{n:04}", kind) for kind in counts for n in range(counts[kind])]
    peers = {node: Peer(node, None, PeerKind(kind)) for node, kind in nodes}
    return SimpleNamespace(
        room_id=room_id,
        peers=peers,
        index_status=status,
        ended=False,
        own_status=lambda: "member",
    )


def admitted(rooms: list) -> tuple[frozenset[str], int]:
    nodes, _, left_out = admission(rooms, {}, "us", lambda peer: False)
    return nodes, left_out


def test_places_are_shared_and_never_exceed_the_sidecars_limit():
    small = room("b", member=3, pending=1)
    hostile = [room(f"a{n:02}", member=40, kicked=20) for n in range(30)]
    left = room("0", status="removed", member=5)  # sorts first, served last
    for crowd in ([room("a", member=600)], hostile):
        nodes, left_out = admitted([*crowd, small, left])
        assert len(nodes) == MAX_ADMITTED
        assert set(small.peers) <= nodes and not set(left.peers) & nodes
        everyone = sum(len(r.peers) for r in [*crowd, small, left])
        assert left_out == everyone - MAX_ADMITTED
        assert nodes == admitted([left, small, *reversed(crowd)])[0]  # no churn
    # With room to spare the others are in too, members ahead of kicked ones.
    assert set(left.peers) <= admitted([small, left])[0]
    assert all("-member-" in node for node in admitted([room("c", kicked=600, member=512)])[0])


def test_a_friend_stays_admitted_and_syncing_beside_a_crowded_room(
    make_cluster, tmp_path, monkeypatch
):
    monkeypatch.setattr(sync_peers, "MAX_ADMITTED", 3)  # the real size is checked above
    cluster = make_cluster("ab")
    cluster.settle()
    a, friend = cluster["a"], cluster["b"].install.link.node_id
    owner = new_signer(1)
    crowded = RoomLog(owner, name="Crowded")
    for seed in range(2, 8):
        joiner = new_signer(seed)
        request = crowded.add(joiner, "join_request", **crowded.request_fields(joiner))
        crowded.add(owner, "override", request=request)
    request = crowded.add(a.signer, "join_request", **crowded.request_fields(a.signer))
    crowded.add(owner, "override", request=request)
    register(a.install.state_dir, tmp_path / "crowded", crowded, crowded.records())
    cluster.tick("a")
    assert len(a.install.link.admitted) == 3 and friend in a.install.link.admitted
    item = cluster.post("a", "still here")
    cluster.tick("b")
    assert cluster.has("b", [item])["accepted"] == [item]


def test_fake_members_cannot_push_out_the_owner_or_managers(tmp_path, monkeypatch):
    monkeypatch.setattr(sync_peers, "MAX_ADMITTED", 3)
    us, owner = new_signer(1), new_signer(2)
    log = RoomLog(owner)
    log.join(us, [owner])
    joiners = [new_signer(seed) for seed in range(3, 11)]
    for joiner in joiners:
        request = log.add(joiner, "join_request", **log.request_fields(joiner))
        log.add(owner, "override", request=request)
    log.add(owner, "promote", member=joiners[-1].pub)
    entry = register(tmp_path / "state", tmp_path / "home", log, log.records())
    crowded = OpenRoom(entry, us.pub)
    crowded.load()
    nodes, _, _ = admission([crowded], {}, us.node, lambda peer: False)
    assert nodes == {owner.node, joiners[-1].node, joiners[0].node}

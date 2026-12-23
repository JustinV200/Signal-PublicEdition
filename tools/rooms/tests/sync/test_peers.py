"""Peer kinds from the log and the pairing host, and the admission they give the sidecar."""

import pytest
from fakes.sync_room import RoomLog, register
from fakes.sync_room import new_signer as signer

from signal_rooms.store import RoomEntry
from signal_rooms.sync import OpenRoom, PeerKind
from signal_rooms.sync.guard import (
    OFFENSES_TO_THROTTLE,
    THROTTLE_S,
    THROTTLES_TO_BLOCK,
    PeerGuard,
    who_of,
)
from signal_rooms.sync.peers import MAX_PENDING_PEERS, Peer, admission, classify


@pytest.fixture
def world(tmp_path):
    """Owner A with members B and C, a pending joiner P, a kicked key K, plus a paired node."""
    a, b, c, p, k = (signer(i) for i in range(1, 6))
    log = RoomLog(a)
    log.join(b, [a])
    log.join(c, [a, b])
    log.join(k, [a, b, c])
    log.kick(a, k)
    log.add(p, "join_request", **log.request_fields(p))  # no votes yet: pending
    entry: RoomEntry = register(tmp_path / "state", tmp_path / "home", log, log.records())
    room = OpenRoom(entry, a.pub)
    room.load()
    return room, {"a": a, "b": b, "c": c, "p": p, "k": k}


def test_classify_kinds(world):
    room, who = world
    paired = {signer(6).node: room.room_id, signer(7).node: "ff" * 32}
    stranger = signer(8).node
    expect = {
        who["b"].node: (PeerKind.MEMBER, who["b"].pub),
        who["p"].node: (PeerKind.PENDING, who["p"].pub),
        who["k"].node: (PeerKind.KICKED, who["k"].pub),  # its device just before the kick
        stranger: (PeerKind.NONE, None),
        signer(7).node: (PeerKind.NONE, None),  # paired, but for another room
        signer(6).node: (PeerKind.PAIRED, None),
    }
    for node, (kind, key) in expect.items():
        peer = classify(room, node, paired)
        assert (peer.kind, peer.key) == (kind, key), node
    assert room.own_status() == "member"


@pytest.mark.parametrize("scenario", ["no rooms", "room with everyone"])
def test_admission_and_hello_gate(world, scenario):
    room, who = world
    own, paired = who["a"].node, {signer(6).node: room.room_id}
    blocked = lambda peer: peer.node == who["c"].node  # noqa: E731
    if scenario == "no rooms":
        assert admission([], {}, own, blocked) is None  # M3 behaviour: hello stays open
        return
    nodes, hello_open, left_out = admission([room], paired, own, blocked)
    # members + pending + kicked + paired, minus ourselves and the blocked one; hello shuts (A16)
    assert nodes == {who["b"].node, who["p"].node, who["k"].node, signer(6).node}
    assert hello_open is False and left_out == 0
    assert Peer(own, who["a"].pub, PeerKind.MEMBER) in room.peers.values()


def test_pending_peers_are_capped_the_same_on_every_replica(tmp_path):
    # Regression: each stranger join became a pending peer we admit and pull from, so a
    # pending peer's reply of joins multiplied peers every cycle.
    a, b = signer(1), signer(2)
    log = RoomLog(a)
    log.join(b, [a])
    requests = [
        log.add(s, "join_request", **log.request_fields(s))
        for s in (signer(100 + i) for i in range(MAX_PENDING_PEERS + 10))
    ]
    approved = max(requests)
    log.add(a, "approve", request=approved)  # B hasn't voted: still pending
    room = OpenRoom(register(tmp_path / "st", tmp_path / "home", log, log.records()), b.pub)
    room.load()
    pending = {p.node for p in room.peers.values() if p.kind is PeerKind.PENDING}
    endpoints = {h: room.view.current().requests[h].endpoint for h in requests}
    chosen = [approved] + sorted(set(requests) - {approved})[: MAX_PENDING_PEERS - 1]
    assert pending == {endpoints[h] for h in chosen}


def test_request_naming_a_joiners_node_doesnt_take_it_over(tmp_path):
    # Regression: X filed a request naming honest joiner H's node, so H was charged to X's key
    # (blocked once X misbehaved from its own node) and H's join never reached the room.
    a, b, h, x = signer(1), signer(2), signer(3), signer(4)
    log = RoomLog(a)
    log.join(b, [a])
    for endpoint in (x.node, h.node):
        # a real pass for the named endpoint: the pass binds it to X's key, not to H's node
        log.add(x, "join_request", **log.request_fields(x, endpoint=endpoint))
    room = OpenRoom(register(tmp_path / "st", tmp_path / "home", log, log.records()), a.pub)
    room.load()
    paired = {h.node: room.room_id}  # H just confirmed A's code
    clock = [0.0]
    guard = PeerGuard(clock=lambda: clock[0])
    for _ in range(THROTTLES_TO_BLOCK):  # X offends from its own node until blocked
        for _ in range(OFFENSES_TO_THROTTLE):
            guard.offense(who_of(x.node, x.pub))
        clock[0] += THROTTLE_S + 1
    assert guard.is_blocked(x.pub)
    is_blocked = lambda peer: guard.is_blocked(who_of(peer.node, peer.guard_key))  # noqa: E731
    peer = classify(room, h.node, paired)
    assert (peer.kind, peer.key) == (PeerKind.PAIRED, None)
    assert not is_blocked(room.peers[h.node]) and not is_blocked(peer)
    assert h.node in admission([room], paired, a.node, is_blocked)[0]

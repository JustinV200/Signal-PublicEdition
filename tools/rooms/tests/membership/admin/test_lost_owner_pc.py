"""An owner who lost their PC joins from a new one and takes the room back with the code."""

import pytest
from fakes.join_cluster import JoinCluster
from fakes.join_steps import approve, confirm, index_status, pair, stage

from signal_rooms.membership.admin import (
    AdminDeps,
    RotateRequest,
    kick,
    promote,
    rotate_owner_key,
    sign_entry,
)
from signal_rooms.membership.join import create_room, make_code


def _admin(cluster: JoinCluster, name: str) -> AdminDeps:
    deps = cluster[name].deps
    return AdminDeps(deps.identity, deps.state_dir, deps.rooms_home, deps.engine, deps.clock)


@pytest.fixture
def cluster(tmp_path):
    made = JoinCluster(tmp_path, "abcn")
    yield made
    made.close()


def test_a_parent_beside_the_vote_that_let_the_new_pc_in_keeps_its_device(cluster):
    """C signs before seeing B's override. The rotate names the override, so it goes first: else N
    would be owner with no device, its code spent."""
    made = create_room(cluster["a"].deps, "Proof room", "full_trust")
    room = made.room
    for name in "bc":
        pair(cluster, name, make_code(cluster["a"].deps, room)["code"])
        confirm(cluster, name, room)
        approve(cluster, "a", room, cluster[name], choice="override")
        assert stage(cluster, name, room) == "joined"
    promote(_admin(cluster, "a"), room, cluster["b"].key)
    cluster.settle()
    cluster.offline("a")
    pair(cluster, "n", make_code(cluster["b"].deps, room)["code"])
    confirm(cluster, "n", room)
    cluster.settle()
    link = cluster["c"].install.link
    cluster.offline("c")
    approve(cluster, "b", room, cluster["n"], choice="override")
    side = sign_entry(_admin(cluster, "c"), room, "device_rebind", {"endpoint": link.node_id})
    cluster.network.links[link.node_id] = link
    cluster["c"].start_inbox()
    assert stage(cluster, "n", room) == "joined"

    n, key = _admin(cluster, "n"), cluster["n"].key
    view = cluster["n"].engine.rooms.get(room).view
    assert view.head == side["entry"]  # what a page would preselect
    assert rotate_owner_key(n, room, RotateRequest(made.recovery_code, key, view.head))
    now = cluster["n"].engine.rooms.get(room).view.current()
    assert now.owner == key and now.endpoints[key] == cluster["n"].node


def test_a_new_pc_joins_and_takes_over_with_the_code(cluster):
    """A owns the room, B is its only manager, and A's PC is gone. N is A's new PC."""
    made = create_room(cluster["a"].deps, "Proof room", "full_trust")
    room = made.room
    pair(cluster, "b", make_code(cluster["a"].deps, room)["code"])
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])
    assert stage(cluster, "b", room) == "joined"
    promote(_admin(cluster, "a"), room, cluster["b"].key)
    post = cluster["a"].engine.content.post(room, "chat", {"text": "from the old PC"})
    cluster.settle()
    cluster.offline("a")

    pair(cluster, "n", make_code(cluster["b"].deps, room)["code"])
    confirm(cluster, "n", room)
    approve(cluster, "b", room, cluster["n"], choice="override")
    assert stage(cluster, "n", room) == "joined"
    assert index_status(cluster, "n", room) == "member"

    view = cluster["n"].engine.rooms.get(room).view
    request = RotateRequest(made.recovery_code, cluster["n"].key, view.head)
    assert rotate_owner_key(_admin(cluster, "n"), room, request)["recovery_code"]
    cluster.settle()
    for name in "bn":
        opened = cluster[name].engine.rooms.get(room)
        state = opened.view.current()
        assert state.owner == cluster["n"].key and cluster["a"].key not in state.members
        assert state.endpoints[cluster["n"].key] == cluster["n"].node
        assert cluster["a"].node not in opened.peers  # the stolen PC gets nothing new
        assert post.hash in [r.hash for r in opened.items.accepted()]
    kick(_admin(cluster, "n"), room, cluster["b"].key)

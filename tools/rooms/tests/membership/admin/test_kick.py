"""Kick and reinstate on a fake network: content stops, the log doesn't, the old device returns."""

from signal_rooms.membership.admin import kick, reconcile_all, reinstate
from signal_rooms.store import get_room


def test_kick_stops_content_but_not_the_log(make_cluster, deps):
    cluster = make_cluster("abc")
    cluster.settle()
    kick(deps(cluster, "a"), cluster.room_id, cluster["c"].signer.pub)
    cluster.settle()
    assert cluster["c"].room.own_status() == "kicked"
    assert reconcile_all(deps(cluster, "c")) == [cluster.room_id]
    assert get_room(cluster["c"].install.state_dir, cluster.room_id).status == "removed"
    item = cluster.post("b", "after the kick")
    cluster.settle()
    assert cluster.has("a", [item])["accepted"] == [item]
    assert cluster.has("c", [item])["accepted"] == []
    assert cluster["c"].room.view.head == cluster["a"].room.view.head  # the log kept flowing


def test_reinstate_binds_old_device(make_cluster, deps):
    cluster = make_cluster("abc")
    cluster.settle()
    c = cluster["c"]
    kick(deps(cluster, "a"), cluster.room_id, c.signer.pub)
    cluster.settle()
    reconcile_all(deps(cluster, "c"))
    reinstate(deps(cluster, "a"), cluster.room_id, c.signer.pub)
    cluster.settle()
    assert c.room.own_status() == "member"
    assert cluster["a"].room.view.current().endpoints[c.signer.pub] == c.signer.node
    reconcile_all(deps(cluster, "c"))
    assert get_room(c.install.state_dir, cluster.room_id).status == "member"
    item = cluster.post("c", "I am back")
    cluster.settle()
    assert cluster.has("a", [item])["accepted"] == [item]

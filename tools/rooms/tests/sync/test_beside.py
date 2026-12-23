"""The entries a hand-over names travel with it."""

from fakes.sync_room import signed_entry

from signal_rooms.membership.admin import AdminDeps, transfer
from signal_rooms.signing import record_hash
from signal_rooms.wire import encode_request, parse_reply


def test_a_named_entry_arrives_before_the_hand_over_that_names_it(make_cluster, tmp_path):
    cluster = make_cluster("ab")
    a, b = cluster["a"], cluster["b"]
    cluster.settle()
    base = cluster.log.entries[-2]  # one entry back, so the next one is on its own branch
    # A's own entry that the hand-over's parent doesn't cover
    side_record, side = signed_entry(
        a.signer, cluster.log, record_hash(base), 40, "device_rebind", endpoint="cd" * 32
    )
    a.engine.append_entry(cluster.room_id, side_record)
    deps = AdminDeps(a.install.identity, a.install.state_dir, tmp_path / "homes", a.engine)
    use = transfer(deps, cluster.room_id, b.signer.pub, False, cluster.log.recovery_code)["entry"]
    assert side in a.room.log.get(use).body["beside"]

    frame = encode_request("want_entries", cluster.room_id, {"have": [], "hashes": [use]})
    raw = b.install.link.send(a.install.link.node_id, frame)["frame"]
    sent = [record_hash(r) for r in parse_reply(raw, "want_entries").body["entries"]]
    assert sent.index(side) < sent.index(use)

    cluster.settle()
    assert b.room.view.current().owner == b.signer.pub
    assert b.room.log.get(side) is not None

"""The engine on a fake network: notify, catch-up through a third member, drops and kicks."""

import json
import shutil
import time
from pathlib import Path

import pytest
from fakes.sync_room import RoomLog, register

from signal_rooms.content import ItemError, item_bundle
from signal_rooms.sidecar import SidecarError
from signal_rooms.sync.content_api import RoomContentApi
from signal_rooms.sync.rooms import FOLDER_MISSING, RoomSet
from signal_rooms.sync.ticker import CYCLE_S
from signal_rooms.wire import encode_request, parse_reply


def node_of(cluster, name: str) -> str:
    return cluster[name].install.link.node_id


def test_post_notifies_online_member(make_cluster):
    cluster = make_cluster("ab")
    cluster.settle()
    item = cluster.post("a", "hello B")
    cluster.tick("a", jump=1)  # sends the notify; no cycle is due
    cluster.tick("b", jump=1)  # B's inbox queued a pull from the notify
    assert cluster.has("b", [item]) == {"accepted": [item], "with_fields": [item]}


def test_a_refused_admission_admits_nobody(make_cluster):
    cluster = make_cluster("ab")
    link = cluster["a"].install.link
    real = link.admit

    def refuse(node_ids, hello_open):
        if node_ids:
            raise SidecarError("bad list", 400)
        return real(node_ids, hello_open)

    real([node_of(cluster, "b")], False)
    link.admit = refuse
    cluster.tick("a")
    assert link.admitted == set()
    link.admit = real  # and the next good post puts everyone back
    cluster.tick("a", jump=1)
    assert link.admitted == {node_of(cluster, "b")}


def test_a_first_failure_is_retried_in_the_next_cycle(make_cluster):
    cluster = make_cluster("ab")
    cluster.settle()
    cluster.tick("a")  # poll links now, so b's link isn't seen as new (that resets the backoff)
    cluster.offline("b")
    link = cluster["a"].install.link
    real = link.send
    # The failing pull takes time, so "30 s after it ended" is past the next cycle.
    link.send = lambda *args, **kwargs: (time.sleep(0.05), real(*args, **kwargs))[1]
    cluster.tick("a")  # the pull fails
    link.send = real
    cluster.online("b")
    item = cluster.post("b", "back again")
    cluster.tick("a", jump=CYCLE_S)
    assert cluster.has("a", [item])["with_fields"] == [item]


def test_offline_member_catches_up_through_third(make_cluster):
    cluster = make_cluster("abc")
    cluster.settle()
    for name in "abc":  # hello is shut and each node admits the others (A16)
        link = cluster[name].install.link
        assert link.hello_open is False
        assert link.admitted == {node_of(cluster, n) for n in "abc" if n != name}
    cluster.offline("c")
    items = [cluster.post("a", f"line {i}") for i in range(3)]
    cluster.tick("a", jump=1)  # notifies B; C is unreachable (not an offense)
    cluster.tick("b", jump=1)
    assert cluster.has("b", items)["with_fields"] == items
    cluster.offline("a")
    cluster.online("c")
    cluster.tick("c")  # C's cycle: A is gone, B has everything
    assert cluster.has("c", items)["with_fields"] == items


def test_mode_drops_send_stubs_then_refetch_on_opt_in(make_cluster):
    def modes(log, signers):
        log.set_mode("full_trust")  # up: each member must opt in
        log.opt_in(signers["b"], "full_trust")

    cluster = make_cluster("abc", mode="read_only_agent", prepare=modes)
    cluster.settle()
    item = cluster.post("a", item_type="file_version", path="a.txt")
    cluster.tick("b")
    cluster.tick("c")
    assert cluster.has("b", [item])["with_fields"] == [item]  # B opted in: full item
    assert cluster.has("c", [item]) == {"accepted": [item], "with_fields": []}  # C: a stub
    record = cluster["a"].room.items.store.get(item)
    full = item_bundle(record, {"path": "a.txt"})
    cluster["c"].room.receive_items([full])  # even a full bundle is stubbed below our mode
    assert cluster.has("c", [item])["with_fields"] == []
    cluster.log.opt_in(cluster["c"].signer, "full_trust")
    for name in "ac":
        cluster.feed(name)
    cluster.tick("c")  # now the fields may be held: fetched by hash
    assert cluster.has("c", [item])["with_fields"] == [item]


def test_kicked_console_gets_log_not_content(make_cluster):
    cluster = make_cluster("abc")
    cluster.settle()
    cluster.log.kick(cluster["a"].signer, cluster["c"].signer)
    cluster.feed("a")
    cluster.feed("b")
    item = cluster.post("a", "after the kick")
    report = cluster["c"].engine.pull(cluster.room_id, node_of(cluster, "a"))
    assert report.ok and report.entries == 1 and report.items == 0  # the kick entry, no content
    assert cluster["c"].room.own_status() == "kicked"
    assert cluster.has("c", [item])["accepted"] == []
    heads = encode_request("heads", cluster.room_id, {"log": [], "items": []})
    raw = cluster["c"].install.link.send(node_of(cluster, "a"), heads)["frame"]
    assert parse_reply(raw, "heads").body["items"] == []  # no item heads to a kicked peer
    frame = encode_request(
        "want_items", cluster.room_id, {"after": [], "hashes": [item], "limit": 8}
    )
    raw = cluster["c"].install.link.send(node_of(cluster, "a"), frame)["frame"]
    assert not parse_reply(raw, "want_items").ok


def test_inbox_routes_pair_and_refuses_strangers(make_cluster):
    cluster = make_cluster("ab", strangers="d")
    cluster.open_doors()
    a, d = cluster["a"], cluster["d"]
    a.install.link.admitted.add(node_of(cluster, "d"))  # let D's frames reach A's inbox
    rendezvous = a.install.link.rendezvous_open(b"\x01" * 32, 60)["node_id"]
    reached = d.install.link.rendezvous_dial(rendezvous, b"pake1")
    assert a.pairing.seen and reached["frame"].startswith(b'{"v":1,"ok":true')
    heads = encode_request("heads", cluster.room_id, {"log": [], "items": []})
    replies = [d.install.link.send(node_of(cluster, "a"), heads)["frame"] for _ in range(12)]
    parsed = [parse_reply(raw, "heads") for raw in replies]
    assert not parsed[0].ok and "not a member" in parsed[0].error  # refused before the body
    assert json.loads(replies[-1])["error"] == "throttled"  # and every refusal is an offense


def test_a_folder_removed_while_open_takes_nothing_until_it_is_back(make_cluster, tmp_path):
    cluster = make_cluster("ab")
    cluster.settle()
    b, room_id = cluster["b"], cluster.room_id
    cluster.post("b", "one")
    cluster.settle()
    folder = Path(b.engine.rooms.get(room_id).folder)
    other = RoomLog(b.signer, name="Other")
    register(b.install.state_dir, tmp_path / "homes" / "b", other, other.records())
    b.engine.rooms.reload()
    shutil.move(folder, tmp_path / "away")

    with pytest.raises(ItemError, match=FOLDER_MISSING):
        cluster.post("b", "two")
    cluster.log.set_mode("full_trust")
    with pytest.raises(OSError, match=FOLDER_MISSING):
        b.engine.append_entry(room_id, cluster.log.entries[-1])
    incoming = cluster.post("a", "from a")
    assert b.engine.pull(room_id, node_of(cluster, "a")).error == FOLDER_MISSING
    assert cluster.has("b", [incoming])["accepted"] == []
    assert not folder.exists()
    assert b.engine.content.post(other.room, "chat", {"text": "fine"})

    shutil.move(tmp_path / "away", folder)
    restarted = RoomSet(b.install.state_dir, b.signer.pub)
    restarted.reload()
    content = RoomContentApi(restarted, b.install.identity, lambda _: None)
    assert content.post(room_id, "chat", {"text": "two"}).body["aseq"] == 2

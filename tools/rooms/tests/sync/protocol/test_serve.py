"""The server and puller on a fake network: long logs in few rounds, replies under the frame cap."""

import json

import pytest
from fakes.sync_room import node_id

from signal_rooms.wire import MAX_FRAME_BYTES, encode_request, parse_reply

BIG_TEXT = "x" * 60_000  # about 60 KiB of fields per item


def long_log(log, signers):
    for i in range(300):
        log.add(log.owner, "setting", key="name", value=f"name {i}")


def big_entries(log, signers):
    """60 entries of about 17 KB each: a reply is cut by bytes long before 256 entries."""
    for i in range(60):
        keys = sorted(node_id(i * 1000 + j) for j in range(256))
        value = {"runs_on": "asker", "member": None, "include": keys, "exclude": []}
        log.add(log.owner, "setting", key="payer", value=value)


@pytest.mark.parametrize("prepare", [long_log, big_entries])
def test_long_log_syncs_in_few_rounds(make_cluster, prepare):
    cluster = make_cluster("ab", partial=("b",), prepare=prepare)
    cluster.open_doors()
    link, sent = cluster["b"].install.link, []
    real_send = link.send

    def counting_send(node, frame, *args, **kwargs):
        sent.append(json.loads(frame)["t"])
        return real_send(node, frame, *args, **kwargs)

    link.send = counting_send
    report = cluster["b"].engine.pull(cluster.room_id, cluster["a"].install.link.node_id)
    assert report.ok and report.entries == len(cluster.log.entries) - 1
    assert sent.count("want_entries") <= 3
    assert cluster["b"].room.tips() == [cluster.log.head]


def test_reply_stays_under_frame_cap(make_cluster):
    cluster = make_cluster("ab")
    cluster.open_doors()
    hashes = [cluster.post("a", BIG_TEXT + str(i)) for i in range(40)]  # 2.4 MB in all
    author = cluster["a"].signer.pub
    body = {"after": [{"author": author, "aseq": 0}], "hashes": [], "limit": 256}
    frame = encode_request("want_items", cluster.room_id, body)
    raw = cluster["b"].install.link.send(cluster["a"].install.link.node_id, frame)["frame"]
    reply = parse_reply(raw, "want_items")
    assert reply.ok and len(raw) <= MAX_FRAME_BYTES and 0 < len(reply.body["items"]) < 40
    report = cluster["b"].engine.pull(cluster.room_id, cluster["a"].install.link.node_id)
    assert report.ok and report.items == 40
    assert cluster.has("b", hashes)["with_fields"] == hashes

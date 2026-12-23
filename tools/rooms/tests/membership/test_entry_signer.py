"""The shared entry signer: a refused draft never lands, and parallel signing never forks."""

import threading

import pytest

from signal_rooms.log.order import LogGraph
from signal_rooms.membership import EntryRefused, sign_and_append


def _entries(room) -> list:
    return [r for h in room.log.hashes() if (r := room.log.get(h)) is not None]


def test_refused_draft_is_not_stored(make_cluster):
    cluster = make_cluster("ab")
    node = cluster["b"]  # a plain member may not change the mode
    before = len(node.room.log.hashes())
    with pytest.raises(EntryRefused):
        sign_and_append(
            node.engine, node.install.identity, cluster.room_id, "mode_change",
            {"mode": "chat_only"}, 1_000,
        )  # fmt: skip
    assert len(node.room.log.hashes()) == before


def test_parallel_signing_never_equivocates(make_cluster):
    cluster = make_cluster("a")
    node = cluster["a"]
    ts = int(cluster.log.now) + 1_000

    def sign_ten(tag: str) -> None:
        for i in range(10):
            sign_and_append(
                node.engine, node.install.identity, cluster.room_id, "setting",
                {"key": "name", "value": f"{tag}{i}"}, ts,
            )  # fmt: skip

    threads = [threading.Thread(target=sign_ten, args=(tag,)) for tag in "xy"]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    records = _entries(node.room)
    assert LogGraph(records).equivocations() == ()
    mine = sorted(
        r.body["seq"] for r in records if r.author == node.install.identity.identity_public_key
    )
    assert mine == list(range(1, len(mine) + 1)) and len(mine) >= 21  # create, code and 20 settings

"""FakeLink's rendezvous methods: no admission, `via: pair` items, close, real Ed25519 ids."""

import threading
from pathlib import Path

import pytest
from fakes.fake_link import FakeNetwork, make_install, rendezvous_id

from signal_rooms.sidecar import SidecarError


def test_fake_rendezvous_round_trip_and_close(tmp_path: Path) -> None:
    network = FakeNetwork()
    a, b = (make_install(network, tmp_path, name).link for name in ("a", "b"))
    key = b"\x07" * 32
    opened = a.rendezvous_open(key, 60)
    assert opened["node_id"] == rendezvous_id(key)
    with pytest.raises(SidecarError) as duplicate:
        a.rendezvous_open(key, 60)
    assert duplicate.value.status == 409

    def respond() -> None:
        item = a.inbox_next(wait_ms=2000)
        assert (item["via"], item["rendezvous"], item["node_id"]) == (
            "pair",
            opened["node_id"],
            b.node_id,
        )
        a.inbox_reply(item["id"], b"re:" + item["frame"])

    responder = threading.Thread(target=respond)
    responder.start()
    # B is admitted nowhere, and the dial still works.
    reply = b.rendezvous_dial(opened["node_id"], b"hi", timeout_ms=2000)
    responder.join()
    assert reply["frame"] == b"re:hi"

    assert a.rendezvous_close(opened["node_id"]) is True
    assert a.rendezvous_close(opened["node_id"]) is False
    with pytest.raises(SidecarError) as gone:
        b.rendezvous_dial(opened["node_id"], b"hi")
    assert gone.value.status == 502

"""FakeLink's message methods behave like the real inbox: replies, admission, expiry."""

import threading
from pathlib import Path

import pytest
from fakes.fake_link import FakeNetwork, make_install

from signal_rooms.sidecar import SidecarError


def test_fake_round_trip_and_admission(tmp_path: Path) -> None:
    network = FakeNetwork()
    a, b, c = (make_install(network, tmp_path, name).link for name in ("a", "b", "c"))
    b.admit([a.node_id], hello_open=True)

    def respond() -> None:
        item = b.inbox_next(wait_ms=2000)
        b.inbox_reply(item["id"], b"re:" + item["frame"])

    responder = threading.Thread(target=respond)
    responder.start()
    reply = a.send(b.node_id, b"hi", timeout_ms=2000)
    responder.join()
    assert reply["frame"] == b"re:hi"
    assert [link["node_id"] for link in a.links()] == [b.node_id]
    # C isn't admitted: refused, and B's inbox stays empty.
    with pytest.raises(SidecarError, match="not admitted"):
        c.send(b.node_id, b"hi", timeout_ms=100)
    assert b.inbox_next(wait_ms=0) is None
    # A request nobody answers times out, and its id is then unknown.
    with pytest.raises(SidecarError, match="timed out"):
        a.send(b.node_id, b"late", timeout_ms=50)
    stale = b.inbox_next(wait_ms=0)
    with pytest.raises(SidecarError) as refused:
        b.inbox_reply(stale["id"], b"too late")
    assert refused.value.status == 409

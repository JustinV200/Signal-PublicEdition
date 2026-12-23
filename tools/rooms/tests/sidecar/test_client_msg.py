"""The message methods of HttpSidecarLink against a stub loopback server with canned replies."""

import base64

import pytest
from sidecar.stub_server import Stub

from signal_rooms.sidecar import MAX_FRAME_BYTES, HttpSidecarLink, SidecarError

B64_HI = base64.b64encode(b"hi").decode()


def test_send_round_trip_encodes_frames(stub: tuple[HttpSidecarLink, Stub]) -> None:
    link, state = stub
    state.replies["/v1/send"] = (200, {"frame": B64_HI, "path": "relay", "kx": "X25519MLKEM768"})
    reply = link.send("ab" * 32, b"\x00\xffreq", addrs=["127.0.0.1:1"], timeout_ms=2000)
    assert reply == {"frame": b"hi", "path": "relay", "kx": "X25519MLKEM768"}
    sent = state.bodies["/v1/send"]
    assert base64.b64decode(sent.pop("frame")) == b"\x00\xffreq"
    assert sent == {"node_id": "ab" * 32, "timeout_ms": 2000, "addrs": ["127.0.0.1:1"]}


@pytest.mark.parametrize(
    "status, reply, words",
    [
        (200, {"frame": B64_HI, "path": "relay"}, "kx"),
        (200, {"frame": "not base64!", "path": "relay", "kx": "k"}, "frame"),
        (200, {"frame": B64_HI, "path": "satellite", "kx": "k"}, "path"),
        (502, {"error": "peer refused: not admitted"}, "not admitted"),
    ],
)
def test_bad_replies_raise_sidecar_error(
    stub: tuple[HttpSidecarLink, Stub], status: int, reply: dict, words: str
) -> None:
    link, state = stub
    state.replies["/v1/send"] = (status, reply)
    with pytest.raises(SidecarError, match=words) as caught:
        link.send("ab" * 32, b"x")
    assert caught.value.status == (status if status != 200 else None)


def test_inbox_next_empty_and_item(stub: tuple[HttpSidecarLink, Stub]) -> None:
    link, state = stub
    state.replies["/v1/inbox/next"] = (200, {})
    assert link.inbox_next(wait_ms=0) is None
    item = {"id": 7, "node_id": "cd" * 32, "frame": B64_HI, "path": "direct"}
    state.replies["/v1/inbox/next"] = (200, item)
    assert link.inbox_next(wait_ms=0) == {
        **item,
        "frame": b"hi",
        "via": "msg",
        "rendezvous": None,
    }
    # A bool is not an id.
    state.replies["/v1/inbox/next"] = (200, {**item, "id": True})
    with pytest.raises(SidecarError, match="id"):
        link.inbox_next(wait_ms=0)


def test_oversize_frame_refused_before_any_call(stub: tuple[HttpSidecarLink, Stub]) -> None:
    link, state = stub
    for frame in (b"", b"x" * (MAX_FRAME_BYTES + 1)):
        with pytest.raises(ValueError):
            link.send("ab" * 32, frame)
        with pytest.raises(ValueError):
            link.inbox_reply(1, frame)
    assert state.bodies == {}

"""The rendezvous methods and the `via` tag of HttpSidecarLink against the stub server."""

import base64

import pytest
from sidecar.stub_server import Stub

from signal_rooms.sidecar import MAX_PAIR_FRAME_BYTES, HttpSidecarLink, SidecarError

B64_HI = base64.b64encode(b"hi").decode()
RENDEZVOUS = "ab" * 32


def test_pair_round_trip_shapes(stub: tuple[HttpSidecarLink, Stub]) -> None:
    link, state = stub
    state.replies["/v1/rendezvous/open"] = (
        200,
        {"node_id": RENDEZVOUS, "direct_addrs": ["1.2.3.4:5"]},
    )
    assert link.rendezvous_open(b"\x01" * 32, 60) == {
        "node_id": RENDEZVOUS,
        "direct_addrs": ["1.2.3.4:5"],
    }
    # The key travels as lowercase hex, the ttl as given.
    assert state.bodies["/v1/rendezvous/open"] == {"secret_key": "01" * 32, "ttl_s": 60}

    state.replies["/v1/rendezvous/dial"] = (200, {"frame": B64_HI, "path": "relay", "kx": "k"})
    reply = link.rendezvous_dial(RENDEZVOUS, b"\x00req", addrs=["1.2.3.4:5"], timeout_ms=2000)
    assert reply == {"frame": b"hi", "path": "relay", "kx": "k"}
    sent = state.bodies["/v1/rendezvous/dial"]
    assert base64.b64decode(sent.pop("frame")) == b"\x00req"
    assert sent == {"node_id": RENDEZVOUS, "timeout_ms": 2000, "addrs": ["1.2.3.4:5"]}

    state.replies["/v1/rendezvous/close"] = (200, {"closed": True})
    assert link.rendezvous_close(RENDEZVOUS) is True
    state.replies["/v1/rendezvous/open"] = (409, {"error": "rendezvous already open"})
    with pytest.raises(SidecarError, match="already open") as caught:
        link.rendezvous_open(b"\x01" * 32, 60)
    assert caught.value.status == 409


@pytest.mark.parametrize(
    "call",
    [
        lambda link: link.rendezvous_open(b"\x01" * 31, 60),
        lambda link: link.rendezvous_open(b"\x01" * 32, 0),
        lambda link: link.rendezvous_open(b"\x01" * 32, 86401),
        lambda link: link.rendezvous_dial(RENDEZVOUS, b""),
        lambda link: link.rendezvous_dial(RENDEZVOUS, b"x" * (MAX_PAIR_FRAME_BYTES + 1)),
    ],
)
def test_pair_input_refused_before_call(stub: tuple[HttpSidecarLink, Stub], call) -> None:
    link, state = stub
    with pytest.raises(ValueError):
        call(link)
    assert state.bodies == {}


@pytest.mark.parametrize(
    "extra, expected",
    [
        ({}, ("msg", None)),
        ({"via": "pair", "rendezvous": RENDEZVOUS}, ("pair", RENDEZVOUS)),
        ({"via": "carrier-pigeon"}, SidecarError),
        ({"via": "pair"}, SidecarError),
    ],
)
def test_inbox_next_via_tag(
    stub: tuple[HttpSidecarLink, Stub], extra: dict, expected: object
) -> None:
    link, state = stub
    item = {"id": 7, "node_id": "cd" * 32, "frame": B64_HI, "path": "direct", **extra}
    state.replies["/v1/inbox/next"] = (200, item)
    if expected is SidecarError:
        with pytest.raises(SidecarError):
            link.inbox_next(wait_ms=0)
        return
    got = link.inbox_next(wait_ms=0)
    assert (got["via"], got["rendezvous"]) == expected

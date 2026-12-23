"""The member relay methods of HttpSidecarLink against the stub server."""

import base64

import pytest
from sidecar.stub_server import Stub

from signal_rooms.sidecar import HttpSidecarLink, RelayStart, SidecarError

ROOM, NODE = "ab" * 32, "cd" * 32
URLS = {"relay_url": "https://127.0.0.1:7000", "local_url": "https://127.0.0.1:7000"}


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_relay_round_trip_shapes(stub: tuple[HttpSidecarLink, Stub]) -> None:
    link, state = stub
    job = RelayStart(ROOM, "127.0.0.1:0", "127.0.0.1", None, b"cert", b"secret", (NODE,))
    assert "secret" not in repr(job)
    state.replies["/v1/member_relay/start"] = (200, URLS)
    assert link.relay_start(job) == URLS
    assert state.bodies["/v1/member_relay/start"] == {
        "room_id": ROOM,
        "bind": "127.0.0.1:0",
        "public_ip": "127.0.0.1",
        "public_port": None,
        "cert_der": b64(b"cert"),
        "key_der": b64(b"secret"),
        "members": [NODE],
    }
    state.replies["/v1/member_relay/routes"] = (200, {"routes": 1})
    route = {"relay_url": URLS["relay_url"], "cert_der": b"cert", "peers": [NODE]}
    assert link.relay_routes([route]) == 1
    assert state.bodies["/v1/member_relay/routes"] == {
        "routes": [{**route, "cert_der": b64(b"cert")}]
    }
    state.replies["/v1/member_relay/stop"] = (200, {"stopped": True})
    assert link.relay_stop(ROOM) is True
    row = {"room_id": ROOM, "relay_url": "u", "members": 1, "clients": [NODE]}
    state.replies["/v1/member_relay/list"] = (200, {"relays": [row]})
    assert link.relay_list() == [row]
    state.replies["/v1/member_relay/list"] = (200, {"relays": [{**row, "clients": [1]}]})
    with pytest.raises(SidecarError):
        link.relay_list()
    state.replies["/v1/member_relay/list"] = (200, {"relays": [], "used_bytes": 7})
    assert link.relay_used_bytes() == 7
    for bad in ({"relays": []}, {"used_bytes": -1}, {"used_bytes": True}):
        state.replies["/v1/member_relay/list"] = (200, bad)
        with pytest.raises(SidecarError):
            link.relay_used_bytes()

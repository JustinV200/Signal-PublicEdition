"""The choices that open a port: which address a relay is told to use, and which port it keeps."""

import pytest

from signal_rooms.member_relay.config import (
    MemberRelayError,
    RelayHostConfig,
    pick_address,
    port_for,
)

SET = "93.184.216.34"
SEEN = ["192.168.1.10:5000", "[2606:4700::1]:5000", "8.8.8.8:5000", "1.1.1.1:5000", "junk"]


@pytest.mark.parametrize(
    ("public_ip", "addrs", "loopback", "expected"),
    [
        (SET, SEEN, False, ("0.0.0.0:7843", SET)),  # the set address wins
        (None, SEEN, False, ("0.0.0.0:7843", "1.1.1.1")),  # global IPv4 only, stable
        (None, ["192.168.1.10:5000", "[2606:4700::1]:5000"], False, None),  # none: refuse
        (SET, SEEN, True, ("127.0.0.1:0", "127.0.0.1")),
    ],
)
def test_pick_address(public_ip, addrs, loopback, expected):
    config = RelayHostConfig(public_ip)
    if expected is None:
        with pytest.raises(MemberRelayError):
            pick_address(config, 7843, addrs, loopback)
    else:
        assert pick_address(config, 7843, addrs, loopback) == expected


def test_port_for_keeps_fills_reuses_and_refuses():
    rooms = [str(n) * 64 for n in range(1, 7)]
    config = RelayHostConfig(ports={rooms[0]: 7843, rooms[1]: 7845})
    assert port_for(config, rooms[1], rooms) == (config, 7845)  # kept
    config, port = port_for(config, rooms[2], rooms[:3])
    assert port == 7844  # the lowest free
    config, port = port_for(config, rooms[3], rooms[:4])
    assert port == 7846
    config, port = port_for(config, rooms[4], rooms[1:5])
    assert port == 7843 and rooms[0] not in config.ports  # taken from a room that is off
    with pytest.raises(MemberRelayError):
        port_for(config, rooms[5], rooms)

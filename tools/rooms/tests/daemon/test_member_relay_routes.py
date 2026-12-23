"""The /member_relay routes: opening a port is console only, and only for a room we are in."""

import asyncio
from types import SimpleNamespace

import pytest

from signal_rooms.daemon.api.request import Request
from signal_rooms.daemon.api.route_slots import RouteSlots
from signal_rooms.daemon.api.route_table import build_route_table, dispatch
from signal_rooms.daemon.api.route_types import Caller, CallerRefused
from signal_rooms.daemon.api.routes import member_relay as routes
from signal_rooms.daemon.service import ServiceError

ROOM = "ab" * 32


def make_context(tmp_path) -> SimpleNamespace:
    rooms = SimpleNamespace(get=lambda room: None, all=lambda: [])
    components = {"sync": SimpleNamespace(rooms=rooms), "member_relay": object()}
    return SimpleNamespace(state_dir=tmp_path, test_signing=False, component=components.__getitem__)


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/member_relay/set", {"room": ROOM, "on": True}),
        ("/member_relay/address", {"public_ip": None, "port_base": 7843}),
    ],
)
def test_the_cli_token_cannot_open_a_port(tmp_path, path, body):
    table = build_route_table([routes])
    with pytest.raises(CallerRefused):
        request = Request(path, body, Caller.CLI)
        asyncio.run(dispatch(table, make_context(tmp_path), request, RouteSlots(table)))


def test_console_refusals_and_address(tmp_path):
    table = {route.path: route.handler for route in routes.ROUTES}
    context = make_context(tmp_path)
    with pytest.raises(ServiceError, match="aren't a member"):
        table["/member_relay/set"](context, {"room": ROOM, "on": True})
    with pytest.raises(ServiceError, match="IPv4"):
        table["/member_relay/address"](context, {"public_ip": "host.example", "port_base": 7843})
    body = {"public_ip": "93.184.216.34", "port_base": 9000}
    assert table["/member_relay/address"](context, body) == body

"""The /agent routes: who may call each, and Clear needs a confirm."""

from types import SimpleNamespace

import pytest

from signal_rooms.daemon.api.route_types import Caller
from signal_rooms.daemon.api.routes.agent import ROUTES
from signal_rooms.daemon.service import ServiceError

BY_PATH = {route.path: route for route in ROUTES}
READS = {"/agent/access", "/agent/tools", "/agent/status", "/agent/info"}


@pytest.mark.parametrize("path", sorted(BY_PATH))
def test_who_may_call(path):
    assert (Caller.CLI in BY_PATH[path].callers) is (path in READS)
    assert Caller.CONSOLE in BY_PATH[path].callers


def test_clear_needs_confirm():
    agent = SimpleNamespace(clear=lambda room: {"entry": "e", "also": []})
    context = SimpleNamespace(component=lambda name: agent)
    clear = BY_PATH["/agent/clear"].handler
    for body in ({"room": "ef" * 32}, {"room": "ef" * 32, "confirm": False}):
        with pytest.raises(ServiceError):
            clear(context, body)
    assert clear(context, {"room": "ef" * 32, "confirm": True})["entry"] == "e"

"""The /admin routes: who may call each, and the test-signing gate."""

from types import SimpleNamespace

import pytest

from signal_rooms.daemon.api.route_types import Caller
from signal_rooms.daemon.api.routes.admin import ROUTES
from signal_rooms.daemon.service import ServiceError

ROOM = "ef" * 32
BY_PATH = {route.path: route for route in ROUTES}
# The reads: any caller may use them (everything else signs, so only the console).
OPEN = {"/admin/log", "/admin/view", "/admin/preview", "/admin/opt_in/summary"}


@pytest.mark.parametrize("path", sorted(BY_PATH))
def test_who_may_call(path):
    """Every route that signs is console only; only the reads are open to the CLI."""
    assert Caller.CONSOLE in BY_PATH[path].callers
    assert (Caller.CLI in BY_PATH[path].callers) is (path in OPEN)


def test_test_sign_needs_the_gate():
    context = SimpleNamespace(test_signing=False)
    body = {"room": ROOM, "op": "kick", "fields": {}}
    with pytest.raises(ServiceError, match="test signing is off"):
        BY_PATH["/admin/test/sign"].handler(context, body)

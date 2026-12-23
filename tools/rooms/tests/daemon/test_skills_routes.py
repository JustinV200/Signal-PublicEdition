"""The /skills routes: who may call each, and the test-run gate."""

from types import SimpleNamespace

import pytest

from signal_rooms.daemon.api.route_types import Caller
from signal_rooms.daemon.api.routes.skills import ROUTES
from signal_rooms.daemon.service import ServiceError

BY_PATH = {route.path: route for route in ROUTES}
READS = {"/skills/list", "/skills/review", "/skills/preview"}


@pytest.mark.parametrize("path", sorted(BY_PATH))
def test_who_may_call(path):
    """Only the reads are open to the CLI's token (the server answers 403 to the rest)."""
    assert Caller.CONSOLE in BY_PATH[path].callers
    assert (Caller.CLI in BY_PATH[path].callers) is (path in READS)


def test_test_run_needs_the_gate():
    body = {"room": "ef" * 32, "name": "deploy"}
    with pytest.raises(ServiceError, match="test signing is off"):
        BY_PATH["/skills/test/run"].handler(SimpleNamespace(test_signing=False), body)

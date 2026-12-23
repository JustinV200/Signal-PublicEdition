"""The /code/share routes: who may call them. An agent can ask, never read the copy or answer."""

import asyncio
from types import SimpleNamespace

import pytest

from signal_rooms.daemon.api.request import Request
from signal_rooms.daemon.api.route_slots import RouteSlots
from signal_rooms.daemon.api.route_table import dispatch
from signal_rooms.daemon.api.route_types import Caller, CallerRefused
from signal_rooms.daemon.api.routes.code_work.share import ROUTES
from signal_rooms.daemon.service import ServiceError

BY_PATH = {route.path: route for route in ROUTES}


@pytest.mark.parametrize(
    ("path", "cli_allowed"),
    [
        ("/code/share", True),
        ("/code/share/pending", True),
        ("/code/share/content", False),
        ("/code/share/answer", False),
        ("/code/share/setting", False),
    ],
)
def test_the_cli_token_with_test_signing_off(path, cli_allowed):
    """Through the daemon's own dispatch: a refused call never reaches the handler."""
    context = SimpleNamespace(test_signing=False)
    request = Request(path, {}, Caller.CLI)
    # The empty body gets an allowed call as far as the handler, which refuses it.
    with pytest.raises(ServiceError if cli_allowed else CallerRefused):
        asyncio.run(dispatch(BY_PATH, context, request, RouteSlots(BY_PATH)))
    assert Caller.CONSOLE in BY_PATH[path].callers

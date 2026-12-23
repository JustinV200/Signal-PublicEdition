"""The /chat routes: who may call each, and the list reply."""

from types import SimpleNamespace

import pytest

from signal_rooms.chat import MAX_PAGE
from signal_rooms.daemon.api.route_types import Caller
from signal_rooms.daemon.api.routes.chat import ROUTES
from signal_rooms.daemon.service import ServiceError

ROOM = "ef" * 32
BY_PATH = {route.path: route for route in ROUTES}


@pytest.mark.parametrize(("path", "cli_allowed"), [("/chat/send", False), ("/chat/list", True)])
def test_who_may_call(path, cli_allowed):
    assert (Caller.CLI in BY_PATH[path].callers) is cli_allowed
    assert Caller.CONSOLE in BY_PATH[path].callers


def test_list_route_pages():
    thread = SimpleNamespace(messages=(), skipped=2)
    chat = SimpleNamespace(
        thread=lambda room, which: thread,
        labels=lambda: frozenset(),
        message_json=lambda message, labels: {},
    )
    context = SimpleNamespace(component=lambda name: chat)
    handler = BY_PATH["/chat/list"].handler
    assert handler(context, {"room": ROOM}) == {"messages": [], "next": None, "skipped": 2}
    for limit in (0, MAX_PAGE + 1):
        with pytest.raises(ServiceError):
            handler(context, {"room": ROOM, "limit": limit})

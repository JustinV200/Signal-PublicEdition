"""/sync/test/post: console only, and refused unless test signing is on."""

from types import SimpleNamespace

import pytest

from signal_rooms.daemon.api.route_types import Caller
from signal_rooms.daemon.api.routes.sync import ROUTES
from signal_rooms.daemon.service import ServiceError

ROOM = "ef" * 32
POST = next(route for route in ROUTES if route.path == "/sync/test/post")


@pytest.mark.parametrize("test_signing", [False, True])
def test_test_post_needs_test_signing(test_signing):
    posted = []

    def post(room, item_type, fields):
        posted.append((room, item_type, fields))
        return SimpleNamespace(hash="ab" * 32)

    engine = SimpleNamespace(content=SimpleNamespace(post=post))
    context = SimpleNamespace(test_signing=test_signing, component=lambda name: engine)
    assert POST.callers == frozenset({Caller.CONSOLE})  # the CLI token never signs
    body = {"room": ROOM, "text": "hi"}
    if not test_signing:
        with pytest.raises(ServiceError, match="test signing is off"):
            POST.handler(context, body)
        assert posted == []
    else:
        assert POST.handler(context, body) == {"hash": "ab" * 32}
        assert posted == [(ROOM, "chat", {"text": "hi"})]

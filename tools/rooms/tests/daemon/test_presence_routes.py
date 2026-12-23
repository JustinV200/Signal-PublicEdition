"""The /presence routes: who may call them, and a sent chat line ending "typing"."""

from types import SimpleNamespace

from signal_rooms.daemon.api.route_types import Caller
from signal_rooms.daemon.api.routes.chat import ROUTES as CHAT_ROUTES
from signal_rooms.daemon.api.routes.presence import ROUTES

ROOM = "ef" * 32


def test_who_may_call():
    open_to_cli = [route.path for route in ROUTES if Caller.CLI in route.callers]
    assert open_to_cli == ["/presence/view"]
    assert all(Caller.CONSOLE in route.callers for route in ROUTES)


def test_chat_send_stops_typing_and_survives_no_presence():
    stopped: list[str] = []
    chat = SimpleNamespace(send=lambda room, text: SimpleNamespace(hash="h", body={"ts": 1}))
    presence = SimpleNamespace(stop_typing=stopped.append)
    send = next(route.handler for route in CHAT_ROUTES if route.path == "/chat/send")
    for components in ({"presence": presence}, {}):
        context = SimpleNamespace(component=lambda name: chat, components=components)
        assert send(context, {"room": ROOM, "text": "hi"}) == {"hash": "h", "ts": 1}
    assert stopped == [ROOM]

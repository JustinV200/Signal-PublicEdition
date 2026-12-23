"""RpcRouter: one handler per method, refused below its mode, no duplicates."""

from types import SimpleNamespace

import pytest

from signal_rooms.sync.peers import PeerKind
from signal_rooms.sync.protocol import RpcRouter, Sender
from signal_rooms.wire import Request


def _sender(mode: str = "full_trust") -> Sender:
    room = SimpleNamespace(
        dm=False, content_open=lambda: True, own_mode=lambda: "full_trust", mode_of=lambda key: mode
    )
    return Sender("n" * 64, "k" * 64, PeerKind.MEMBER, room, "ab" * 32)


def _call(router: RpcRouter, method: str, sender: Sender):
    return router.handle(Request("rpc", "ab" * 32, {"method": method, "args": {"x": 1}}), sender)


@pytest.mark.parametrize(
    ("method", "mode", "error"),
    [
        ("echo", "full_trust", None),
        ("nope", "full_trust", "unknown method"),
        ("echo", "chat_only", "not allowed in this mode"),
    ],
)
def test_router(method, mode, error):
    router = RpcRouter()
    router.add("echo", lambda args, sender: {"got": args["x"]}, min_mode="full_trust")
    if error:
        with pytest.raises(ValueError, match=error):
            _call(router, method, _sender(mode))
    else:
        assert _call(router, method, _sender(mode)) == {"result": {"got": 1}}
    with pytest.raises(ValueError, match="already"):
        router.add("echo", lambda args, sender: {})

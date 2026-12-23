"""The asking side: a peer's reply is checked and capped, and the CLI frames it."""

from types import SimpleNamespace

import pytest

from signal_rooms.cli import main
from signal_rooms.cli.commands.code_work import ask as ask_command
from signal_rooms.code.ask import asker
from signal_rooms.daemon import DaemonError
from signal_rooms.daemon.api.routes.code_work import ROUTES
from signal_rooms.daemon.service import ServiceError

ROOM = "ab" * 32
GOOD = {"state": "done", "text": "ok", "error": None, "truncated": False}
RESULT = next(route for route in ROUTES if route.path == "/code/ask/result")


@pytest.mark.parametrize(
    "reply",
    [
        {**GOOD, "text": "x" * 100_000},
        {**GOOD, "state": "nope"},
        {**GOOD, "text": 5},
        {**GOOD, "path": "extra"},
        {"state": "done"},
    ],
)
def test_a_peer_reply_is_refused_or_capped(monkeypatch, reply):
    monkeypatch.setattr(asker, "_call", lambda *args: reply)
    context = SimpleNamespace(component=lambda name: None)
    body = {"room": ROOM, "member": ROOM, "ask": "1" * 32}
    if reply.get("text") == "x" * 100_000:
        answer = RESULT.handler(context, body)
        assert len(answer["text"]) == 49_152 and answer["truncated"] is True
    else:
        with pytest.raises(ServiceError, match="wrong shape"):
            RESULT.handler(context, body)


def test_the_cli_frames_the_answer(monkeypatch, capsys):
    replies = {"/code/ask/send": {"ask": "1" * 32}, "/code/ask/result": {**GOOD, "text": "<b>"}}

    class Client:
        def __init__(self, *args):
            pass

        def call(self, path, body, timeout_s):
            return replies[path]

    monkeypatch.setattr(ask_command, "DaemonClient", Client)
    monkeypatch.setattr(ask_command, "POLL_S", 0)
    assert main(["ask", "--room", ROOM, "--member", ROOM, "hi"]) == 0
    out = capsys.readouterr().out
    assert "<untrusted_room_content>" in out
    assert "<b>" not in out


@pytest.mark.parametrize(("failures", "code"), [(1, 0), (10**9, 1)])
def test_a_failed_poll_is_retried_and_the_ask_id_shown(monkeypatch, capsys, failures, code):
    left = [failures]

    class Client:
        def __init__(self, *args):
            pass

        def call(self, path, body, timeout_s):
            if path == "/code/ask/send":
                return {"ask": "1" * 32}
            if left[0]:
                left[0] -= 1
                raise DaemonError("timed out")
            return GOOD

    monkeypatch.setattr(ask_command, "DaemonClient", Client)
    monkeypatch.setattr(ask_command, "POLL_S", 0.01)
    assert main(["ask", "--room", ROOM, "--member", ROOM, "--wait", "1", "hi"]) == code
    assert "1" * 32 in capsys.readouterr().err

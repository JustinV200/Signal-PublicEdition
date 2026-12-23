"""The preview request speaks audiohub's wire format and turns every failure into words."""

import json
import socket
import threading

import pytest

from signal_console.hub import preview
from signal_console.hub.preview import request_hub_preview

TOKEN = "hub-token"


def _serve_once(server: socket.socket, reply: bytes, received: list[dict]) -> None:
    """Accept one connection, record its request line, and send `reply`."""
    connection, _ = server.accept()
    with connection, connection.makefile("rb") as stream:
        received.append(json.loads(stream.readline()))
        connection.sendall(reply)


OLD_HUB = b'{"ok": false, "error": "a command request must be {\\"token\\", \\"command\\"}"}\n'


@pytest.mark.parametrize(
    ("reply", "has_token", "ok", "words"),
    [
        (b'{"ok": true}\n', True, True, "Playing bm_george through Voice."),
        (OLD_HUB, True, False, preview.OLD_HUB_WORDS),
        (b"", True, False, preview.NO_ANSWER_WORDS),  # the hub hung up without a reply
        (b"", False, False, preview.NOT_RUNNING_WORDS),  # no token file: the hub isn't running
    ],
    ids=["playing", "old-hub", "no-reply", "not-running"],
)
def test_request_hub_preview(tmp_path, reply, has_token, ok, words) -> None:
    token_path = tmp_path / "ipc-token"
    if has_token:
        token_path.write_text(TOKEN, encoding="ascii")
    received: list[dict] = []
    with socket.create_server(("127.0.0.1", 0)) as server:
        thread = threading.Thread(target=_serve_once, args=(server, reply, received), daemon=True)
        if has_token:  # without a token nothing is sent, so nothing would be accepted
            thread.start()
        outcome = request_hub_preview("bm_george", token_path, server.getsockname()[1])
    assert outcome.ok is ok and outcome.words.startswith(words)
    if has_token:
        thread.join(5.0)
        assert received == [{"token": TOKEN, "command": "preview", "voice": "bm_george"}]

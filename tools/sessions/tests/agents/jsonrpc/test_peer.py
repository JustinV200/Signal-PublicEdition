"""JsonRpcPeer against a few lines of Python."""

import asyncio
import logging
import os
import sys
from pathlib import Path

import pytest

from claude_sessions.agents.jsonrpc import METHOD_NOT_FOUND, JsonRpcError, JsonRpcPeer, PeerClosed

pytestmark = pytest.mark.asyncio

# Answers calls in reverse order, two at a time, and omits "jsonrpc" as Codex does.
SWAPPER = """
import json, sys
held = []
for line in sys.stdin:
    held.append(json.loads(line))
    if len(held) == 2:
        for message in reversed(held):
            print(json.dumps({"id": message["id"], "result": message["method"]}), flush=True)
        held = []
"""
EXITER = "import sys; sys.stdin.readline(); sys.stderr.write('out of luck'); sys.exit(2)"
OVERSIZE = """
import sys
sys.stdin.readline()
sys.stdout.write('{"x": "' + 'a' * (9 * 1024 * 1024) + '"}\\n')
sys.stdout.flush()
sys.stdin.read()
"""
# Sends a request of its own, then hands our reply back as a notification.
ASKER = """
import json, sys
print(json.dumps({"id": 7, "method": "no/such", "params": {}}), flush=True)
reply = json.loads(sys.stdin.readline())
print(json.dumps({"method": "echo", "params": reply}), flush=True)
sys.stdin.read()
"""


def _refuse(method: str, params: dict, request_id: int) -> None:
    raise JsonRpcError(f"no {method}", METHOD_NOT_FOUND)


async def _peer(tmp_path: Path, script: str, on_notification=lambda *_: None) -> JsonRpcPeer:
    peer = JsonRpcPeer(
        (sys.executable, "-c", script), tmp_path, dict(os.environ), _refuse, on_notification
    )
    await peer.start()
    return peer


async def test_interleaved_calls(tmp_path: Path):
    peer = await _peer(tmp_path, SWAPPER)
    replies = await asyncio.gather(peer.call("first", {}, 10), peer.call("second", {}, 10))
    assert replies == ["first", "second"]
    await peer.close()


async def test_exit_fails_waiting_calls(tmp_path: Path):
    peer = await _peer(tmp_path, EXITER)
    with pytest.raises(PeerClosed, match="out of luck"):
        await peer.call("go", {}, 10)
    with pytest.raises(PeerClosed):
        await peer.notify("after", {})
    await peer.close()


async def test_oversize_line_closes(tmp_path: Path):
    peer = await _peer(tmp_path, OVERSIZE)
    with pytest.raises(PeerClosed, match="unreadable"):
        await peer.call("go", {}, 30)
    await peer.close()


async def test_unknown_request_gets_an_error_reply(tmp_path: Path):
    seen = asyncio.get_running_loop().create_future()
    peer = await _peer(tmp_path, ASKER, lambda method, params: seen.set_result(params))
    reply = await asyncio.wait_for(seen, 10)
    assert reply["id"] == 7 and reply["error"]["code"] == METHOD_NOT_FOUND
    await peer.close()


async def test_a_private_agents_stderr_reaches_no_log(tmp_path: Path, caplog):
    caplog.set_level(logging.DEBUG)
    peer = JsonRpcPeer(
        (sys.executable, "-c", EXITER),
        tmp_path,
        dict(os.environ),
        _refuse,
        lambda *_: None,
        is_private=True,
    )
    await peer.start()
    with pytest.raises(PeerClosed):  # The owner's own error keeps the reason.
        await peer.call("go", {}, 10)
    await peer.close()
    assert "out of luck" not in caplog.text

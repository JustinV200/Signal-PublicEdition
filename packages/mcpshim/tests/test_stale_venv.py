"""The stale-venv hint: marker vs uv.lock, and the hint reaching a dead server's error."""

import asyncio
import hashlib
import json
import sys
from pathlib import Path

import pytest

from signal_mcpshim import Shim, ShimTimings
from signal_mcpshim.stale_venv import stale_venv_hint

LOCK = b"lock v1"


def _project(root, marker):
    """A tools/mail project with a lock and a marker (None: no marker file)."""
    folder = root / "tools" / "mail"
    (folder / ".venv").mkdir(parents=True)
    (folder / "uv.lock").write_bytes(LOCK)
    if marker is not None:
        (folder / ".venv" / "signal-synced").write_text(marker)
    return ["uv", "run", "--project", "tools/mail", "--frozen", "--no-sync", "mail", "mcp"]


@pytest.mark.parametrize(
    ("marker", "has_hint"),
    [(hashlib.sha256(LOCK).hexdigest(), False), ("old", True), (None, False)],
    ids=["matches", "differs", "missing"],
)
def test_hint_only_when_the_marker_differs(tmp_path, marker, has_hint):
    command = _project(tmp_path, marker)

    hint = stale_venv_hint(command, tmp_path)

    assert (hint is not None) == has_hint
    assert hint is None or "setup sync mail" in hint


async def test_a_server_that_dies_before_replying_gets_the_hint_in_its_error(tmp_path, monkeypatch):
    _project(tmp_path, "old")
    monkeypatch.chdir(tmp_path)
    fake_server = str(Path(__file__).with_name("fake_server.py"))
    command = [sys.executable, fake_server, "--crash", "--project", "tools/mail"]
    received: asyncio.Queue[dict] = asyncio.Queue()
    timings = ShimTimings(first_respawn_delay=0.01, ready_timeout=0.5)
    shim = Shim(command, lambda line: received.put_nowait(json.loads(line)), timings)
    task = asyncio.create_task(shim.run())
    request = {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"capabilities": {}}}
    shim.feed_client_line(json.dumps(request).encode())
    try:
        reply = await asyncio.wait_for(received.get(), 10)
    finally:
        shim.feed_client_line(None)
        await asyncio.wait_for(task, 10)

    assert "setup sync mail" in reply["error"]["message"]

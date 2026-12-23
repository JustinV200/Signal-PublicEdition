"""DaemonServer.close: a connection a client left open doesn't keep the daemon alive."""

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from claude_sessions.daemon.server import DaemonServer, ListenSpec

CLOSE_TIMEOUT_S = 5.0


@pytest.mark.asyncio
@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps the idle-connection wait")
async def test_close_ends_an_idle_connection(tmp_path: Path) -> None:
    listen = ListenSpec("127.0.0.1", 0, tmp_path / "token")
    manager = SimpleNamespace(is_about_private=lambda op, args: False)
    server = DaemonServer(manager, listen, lambda: None)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.port)
    token = (tmp_path / "token").read_text(encoding="utf-8").strip()
    writer.write((json.dumps({"op": "ping", "args": {}, "token": token}) + "\n").encode())
    assert json.loads(await reader.readline())["ok"]

    await asyncio.wait_for(server.close(), CLOSE_TIMEOUT_S)

    assert await reader.read() == b""
    writer.close()

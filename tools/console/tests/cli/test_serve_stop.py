"""`console serve` stops cleanly on SIGTERM (how systemd stops it), so no daemon.json stays."""

import os
import signal
import sys
import threading
import types

import pytest

from signal_console.cli import commands


@pytest.mark.skipif(sys.platform == "win32", reason="Windows sends no SIGTERM")
@pytest.mark.parametrize("count", [1, 2])
def test_sigterm_is_a_clean_stop_even_when_sent_twice(monkeypatch, tmp_path, count):
    did = []

    async def serve(port, state_dir, web_dir):
        did.append("up")
        for n in range(count):  # systemd and uv both send one
            threading.Timer(0.05 + 0.05 * n, os.kill, (os.getpid(), signal.SIGTERM)).start()
        try:
            await commands.asyncio.sleep(5)
        finally:
            await commands.asyncio.sleep(0.3)  # a second SIGTERM lands during this
            did.append("cleaned up")

    monkeypatch.setattr(commands, "serve", serve)
    monkeypatch.setattr(commands, "log_to_server_log", lambda state_dir: None)
    assert commands.run_serve(types.SimpleNamespace(port=1)) == 0
    assert did == ["up", "cleaned up"]

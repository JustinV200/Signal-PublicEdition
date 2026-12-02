"""Restart the running console server after an update: start the helper, then stop this server.

The helper (helper.py) runs detached, outside this server's process tree, waits
for the port to close, optionally re-syncs the console's packages and starts
`serve` again on the same port. The post-steps only ask for the restart; it
starts once the update's NDJSON reply has been written and ended (the route calls
start_pending), so the page always gets `{"exit": 0}`. This server then stops itself with a
SIGINT to its own process, which asyncio.run turns into the same clean shutdown
as Ctrl+C, so the update's stream finishes first and daemon.json is tidied up.
The page reconnects on its own: page sessions survive a restart (security/sessions.py).
"""

import asyncio
import os
import signal
import sys
import threading
from pathlib import Path

from signal_console.launch import clean_env, spawn_detached
from signal_console.paths import SERVER_LOG_FILE, TOOL_ROOT

HELPER_PATH = Path(__file__).with_name("helper.py")
# A margin after the reply has ended, so the page's read of it completes before the stop.
STOP_DELAY_S = 2.0


class ConsoleRestarter:
    """Restarts the console server it was made in. Safe to call from a worker thread."""

    def __init__(self, port: int, state_dir: Path, loop: asyncio.AbstractEventLoop) -> None:
        """
        Args:
            port: The port this server listens on (the new one takes it over).
            state_dir: The .state folder, for server.log.
            loop: The server's event loop, which the stop is scheduled on.
        """
        self._port = port
        self._state_dir = state_dir
        self._loop = loop
        self._lock = threading.Lock()
        # None: no restart asked for; else whether to re-sync the console's packages first.
        self._pending: bool | None = None

    def __call__(self, sync_console: bool) -> None:
        """Ask for a restart (the post-steps call this from the worker thread).

        Nothing happens until start_pending(), so the update's stream can end first.

        Args:
            sync_console: The helper runs `uv sync --frozen` for the console first.
        """
        with self._lock:
            self._pending = bool(self._pending) or sync_console

    def start_pending(self) -> None:
        """Start an asked-for restart: the helper now, this server's stop STOP_DELAY_S later.

        Called on the server's loop once the update's reply (its `{"exit"}` record) is
        written and ended, so the page always reads the result before the server goes.

        Raises:
            OSError: The helper couldn't start (the server then keeps running).
        """
        with self._lock:
            sync_console, self._pending = self._pending, None
        if sync_console is None:
            return
        # -I: the helper's own folder isn't put on sys.path and no user site is loaded.
        command = [sys.executable, "-I", str(HELPER_PATH), "--port", str(self._port)]
        if sync_console:
            command.append("--sync")
        with (self._state_dir / SERVER_LOG_FILE).open("ab") as log_file:
            spawn_detached(command, TOOL_ROOT, log_file, clean_env(os.environ))
        self._loop.call_later(STOP_DELAY_S, signal.raise_signal, signal.SIGINT)

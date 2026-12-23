"""DaemonClient: rcs's own blocking client for the sessions daemon (NDJSON over loopback, token).

Standalone on purpose (tools stay standalone): a copy of the console's client
(tools/console signal_console/agents/client.py), made blocking because the rcs
daemon is synchronous, and without `subscribe` (main answers texts through its
own rcs_notify, so rcs never reads its stream) or auto-start (the console owns
the daemon). Wire format: one JSON request line `{"op", "args", "token"}`, one
reply line `{"ok": true, "result"}` or `{"ok": false, "error"}`; see
tools/sessions ipc/README.md.
"""

import json
import socket
from pathlib import Path
from typing import Any

from rcs_tool.config import REPO_ROOT

SESSIONS_STATE_DIR = REPO_ROOT / "tools" / "sessions" / ".state"
LOOPBACK_HOST = "127.0.0.1"
DEFAULT_DAEMON_PORT = 8766
# The daemon names its token file `token` on the default port, `token-<port>` elsewhere.
TOKEN_FILE_NAME = "token"
MAX_LINE_BYTES = 1024 * 1024
CONNECT_TIMEOUT_S = 3.0
# ensure_main may restart main from its handoff, so a reply can take a while.
REPLY_TIMEOUT_S = 30.0


class DaemonError(RuntimeError):
    """The daemon can't be reached or refused the request; the message says why."""


class DaemonClient:
    """Sends one request per connection to the sessions daemon."""

    def __init__(self, state_dir: Path = SESSIONS_STATE_DIR, port: int = DEFAULT_DAEMON_PORT):
        """Args: state_dir: the sessions tool's state folder (holds the token file);
        port: the daemon's loopback port (tests pass a fake daemon's)."""
        self._state_dir = state_dir
        self._port = port

    def call(self, op: str, args: dict[str, Any] | None = None) -> Any:
        """Send one request and return the daemon's result.

        Args:
            op: The daemon op, e.g. "ensure_main".
            args: Its arguments.

        Raises:
            DaemonError: No token file, nothing answers, no usable reply, or a refusal.
        """
        name = TOKEN_FILE_NAME
        if self._port != DEFAULT_DAEMON_PORT:
            name = f"{TOKEN_FILE_NAME}-{self._port}"
        try:
            token = (self._state_dir / name).read_text(encoding="utf-8").strip()
            connection = socket.create_connection(
                (LOOPBACK_HOST, self._port), timeout=CONNECT_TIMEOUT_S
            )
        except OSError as error:
            raise DaemonError("the sessions daemon isn't running") from error
        request = json.dumps({"op": op, "args": args or {}, "token": token}) + "\n"
        with connection:
            try:
                connection.settimeout(REPLY_TIMEOUT_S)
                connection.sendall(request.encode("utf-8"))
                with connection.makefile("rb") as replies:
                    line = replies.readline(MAX_LINE_BYTES + 1)
            except OSError as error:  # socket.timeout is an OSError
                raise DaemonError("the sessions daemon sent no reply") from error
        return _result(line)


def _result(line: bytes) -> Any:
    """One reply line's result, or DaemonError."""
    try:
        reply = json.loads(line)
    except ValueError as error:
        raise DaemonError("the sessions daemon sent no usable reply") from error
    if not isinstance(reply, dict) or reply.get("ok") is not True:
        error = reply.get("error") if isinstance(reply, dict) else None
        raise DaemonError(str(error or "the sessions daemon refused the request"))
    return reply.get("result")

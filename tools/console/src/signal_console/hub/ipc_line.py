"""One request line to the voice hub's kernel IPC, and its reply line.

audiohub's kernel server takes UTF-8 JSON lines (tools/audiohub/src/audiohub/kernel/ipc/
README.md). The console speaks that format here without importing audiohub, so the tools
stay independent. Used by the clean shutdown (`shutdown.py`) and the voice preview
(`preview.py`).
"""

import json
import socket

from signal_console.paths import LOOPBACK_HOST

CONNECT_TIMEOUT_S = 3.0
REPLY_TIMEOUT_S = 5.0
# audiohub's lines are capped at 16 KiB; its replies here are a few bytes.
MAX_REPLY_BYTES = 16 * 1024


def exchange_line(port: int, payload: dict[str, str]) -> bytes:
    """Send one request line to the hub's kernel server and return its reply line.

    Raises:
        OSError: The hub can't be reached or didn't reply in time.
    """
    line = json.dumps(payload).encode("utf-8") + b"\n"
    with socket.create_connection((LOOPBACK_HOST, port), timeout=CONNECT_TIMEOUT_S) as connection:
        connection.settimeout(REPLY_TIMEOUT_S)
        connection.sendall(line)
        with connection.makefile("rb") as stream:
            return stream.readline(MAX_REPLY_BYTES)

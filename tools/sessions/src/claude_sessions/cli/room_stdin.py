"""What `sessions room-run` and `sessions room-request` share: one op with its args on stdin.

One JSON object (at most 256 KiB) is read from stdin, which keeps a long thread off
Windows' 32k command line; the running daemon (started if needed) does the op; the result
is printed as one JSON line. A refusal goes to stderr with exit 1.
"""

import asyncio
import json
import sys
from typing import Any

from claude_sessions.config import Settings
from claude_sessions.ipc import DaemonRequestError, call_running_daemon

EXIT_OK = 0
EXIT_REFUSED = 1
MAX_STDIN_BYTES = 256 * 1024


def _read_args() -> dict[str, Any]:
    """One JSON object from stdin; ValueError when it is too big, bad JSON or not an object."""
    raw = sys.stdin.buffer.read(MAX_STDIN_BYTES + 1)
    if len(raw) > MAX_STDIN_BYTES:
        raise ValueError(f"stdin is longer than {MAX_STDIN_BYTES} bytes")
    # utf-8-sig: Windows PowerShell pipes text with a byte order mark.
    data = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("stdin must be one JSON object")
    return data


def run_stdin_op(label: str, op: str, settings: Settings) -> int:
    """Run op with the arguments on stdin; label names the command in a refusal.

    Returns:
        EXIT_OK or EXIT_REFUSED.
    """
    try:
        request = _read_args()
        result = asyncio.run(call_running_daemon(settings, op, request))
    except (ValueError, DaemonRequestError) as error:
        print(f"sessions: {label} refused: {error}", file=sys.stderr)
        return EXIT_REFUSED
    print(json.dumps(result, ensure_ascii=False))
    return EXIT_OK

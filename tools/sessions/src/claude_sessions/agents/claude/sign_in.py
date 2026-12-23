"""Whether Claude Code is signed in, from `claude auth status`.

The reply also holds the account's email and organisation, so only `loggedIn` is read;
nothing else is kept, logged or raised.
"""

import asyncio
import json
import subprocess
import sys
import time

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKError
from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport

TIMEOUT_S = 10
CACHE_S = 300
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

# (when asked, the answer)
_seen: tuple[float, bool | None] | None = None


async def is_signed_in(*, is_fresh: bool = False) -> bool | None:
    """True or False as the CLI says; None when it gives no usable answer.

    Args:
        is_fresh: Ask again even within CACHE_S of the last answer.
    """
    global _seen
    if not is_fresh and _seen is not None and time.monotonic() - _seen[0] < CACHE_S:
        return _seen[1]
    answer = await asyncio.to_thread(_ask)
    _seen = (time.monotonic(), answer)
    return answer


def _command() -> list[str]:
    # shortcut: the SDK's private lookup, as cli_wrapper.py uses, so it's the CLI agents run.
    return [SubprocessCLITransport("", ClaudeAgentOptions())._find_cli(), "auth", "status"]


def _ask() -> bool | None:
    try:
        done = subprocess.run(
            _command(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=TIMEOUT_S,  # run() kills it at the limit
            creationflags=NO_WINDOW,
        )
        # Signed out, it exits 1 with valid JSON, so the exit code says nothing.
        reply = json.loads(done.stdout)
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError, ClaudeSDKError):
        return None  # Not logged: the error can carry the reply.
    value = reply.get("loggedIn") if isinstance(reply, dict) else None
    return value if isinstance(value, bool) else None

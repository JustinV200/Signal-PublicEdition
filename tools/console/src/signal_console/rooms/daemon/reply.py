"""One POST to the rooms daemon, and its reply turned into an object or a RoomsError."""

import json
from typing import Any

import aiohttp

from signal_console.rooms.daemon.record import DaemonRecord
from signal_console.rooms.errors import (
    DAEMON_ERROR_WORDS,
    RoomsError,
    error_for,
    with_code,
)

MAX_REPLY_BYTES = 32 * 1024 * 1024
CONNECT_TIMEOUT_S = 2.0
DEFAULT_TIMEOUT_S = 10.0
SLOW_TIMEOUT_S = 30.0
PREVIEW_TIMEOUT_S = 20.0  # about 11 s in a room with thousands of hostile entries
PEER_TIMEOUT_S = 75.0
# Contract Amendment 48. The daemon spends up to 15 s finding a PC before it posts the ask.
ASK_TIMEOUT_S = 30.0
# Admin writes that take long (contract Amendment 45), and a link, which runs git twice
# (up to 15 s each) before it saves.
_SLOW_PATHS = frozenset({"/admin/leave", "/code/repos/link"})
# Calls that wait on another person's PC.
_PEER_PATHS = frozenset({"/join/pair", "/join/invites/accept", "/join/invite", "/adopt/pair"})
_SLOW_PREFIXES = ("/code/ask/", "/skills/import", "/files/", "/code/share/", "/agent/tools")


class BrokenReply(RoomsError):
    """The daemon broke or answered nonsense (`daemon_error`).

    `seen` is our own account of the reply, safe to log. The daemon's words aren't kept:
    they can hold a local path or another member's text.
    """

    def __init__(self, seen: str) -> None:
        super().__init__(502, "daemon_error", DAEMON_ERROR_WORDS)
        self.seen = seen


def timeout_for(path: str) -> float:
    """How long a call to `path` may take, in seconds (API contract part 2)."""
    if path in _PEER_PATHS:
        return PEER_TIMEOUT_S
    if path == "/admin/preview":
        return PREVIEW_TIMEOUT_S
    if path == "/agent/ask":
        return ASK_TIMEOUT_S
    is_slow = path in _SLOW_PATHS or path.startswith(_SLOW_PREFIXES)
    return SLOW_TIMEOUT_S if is_slow else DEFAULT_TIMEOUT_S


async def post_once(
    session: aiohttp.ClientSession, record: DaemonRecord, path: str, body: bytes
) -> dict[str, Any]:
    """Send `body` to `path` once.

    Returns:
        The reply object of a 200.

    Raises:
        RoomsError: The daemon refused, broke or answered something odd.
        aiohttp.ClientError, TimeoutError: The call itself failed; the client sorts these.
    """
    async with session.post(
        f"http://127.0.0.1:{record.port}{path}",
        data=body,
        headers={
            "Authorization": f"Bearer {record.console_token}",
            "Content-Type": "application/json",
        },
        allow_redirects=False,
        timeout=aiohttp.ClientTimeout(total=timeout_for(path), sock_connect=CONNECT_TIMEOUT_S),
    ) as response:
        length = response.content_length
        if length is None or length > MAX_REPLY_BYTES:
            raise BrokenReply(f"HTTP {response.status}, a reply of unusable length ({length})")
        return _parse(path, response.status, await response.read())


def _parse(path: str, status: int, raw: bytes) -> dict[str, Any]:
    try:
        reply = json.loads(raw)
    except (ValueError, RecursionError):  # RecursionError: nested too deep to parse
        reply = None
    if not isinstance(reply, dict):
        raise BrokenReply(f"HTTP {status} without a JSON object")
    if status == 200:
        return reply
    words = reply.get("error")
    if status != 400 or not isinstance(words, str):
        raise BrokenReply(f"HTTP {status}")
    raise with_code(error_for(path, status, words), reply.get("code"))

"""send_peer: deliver one message to a live Claude Code session's inbox, as a peer session.

The inbox is a named pipe on Windows and a Unix socket on Linux. A sender
writes two newline-terminated JSON lines: an auth line with the session's peer
token (from its registry key file), then the message, whose top-level `from`
names the sender (without it the session sees "unknown"). Claude Code sends
nothing back: a refused token closes the connection at once, so success means
it stays open for REJECT_WATCH_S. The session reads the message as one from
another Claude session, not from its user (adopt-live-session.md, evidence 2).
Linux needs no auth line, but sending it keeps one code path.

Adapted from the retired packages/orchestrator's inbox.py (removed in m1-x01).
"""

import asyncio
import json
import sys

from claude_sessions.daemon.adopt.errors import AdoptInboxError

SENDER = "signal-main"
CONNECT_TIMEOUT_S = 3.0
# How long to watch for Claude Code closing the connection (refused token) after writing.
REJECT_WATCH_S = 0.5


def encode_frames(peer_token: str, text: str, sender: str) -> bytes:
    """The auth and message lines (json.dumps escapes newlines, so text can't break a line)."""
    auth = {"type": "auth", "token": peer_token}
    message = {"type": "user", "from": sender, "message": {"role": "user", "content": text}}
    return f"{json.dumps(auth)}\n{json.dumps(message)}\n".encode()


async def send_peer(socket_path: str, peer_token: str, text: str, sender: str = SENDER) -> None:
    """Write one message to a live session's inbox.

    Args:
        socket_path: The inbox address from the registry entry.
        peer_token: The session's peer token (registry.read_peer_token).
        text: The message.
        sender: The name the session sees the message from.

    Raises:
        AdoptInboxError: The inbox couldn't be opened, or Claude Code closed the
            connection straight away (token refused, or the format changed).
    """
    try:
        transport, watcher = await asyncio.wait_for(_connect(socket_path), CONNECT_TIMEOUT_S)
    except (OSError, TimeoutError) as error:
        raise AdoptInboxError(
            f"can't open the session's inbox ({error}); is it still open?"
        ) from error
    try:
        transport.write(encode_frames(peer_token, text, sender))
        if await watcher.closes_within(REJECT_WATCH_S):
            raise AdoptInboxError(
                "the session's inbox closed the connection: its peer token was refused "
                "or this Claude Code version changed the inbox format"
            )
    finally:
        transport.close()


async def _connect(socket_path: str) -> tuple[asyncio.BaseTransport, "_CloseWatcher"]:
    """Open the inbox: a named pipe on Windows (needs the proactor loop), else a Unix socket."""
    loop = asyncio.get_running_loop()
    if sys.platform == "win32":
        return await loop.create_pipe_connection(_CloseWatcher, socket_path)  # type: ignore[attr-defined]
    return await loop.create_unix_connection(_CloseWatcher, socket_path)


class _CloseWatcher(asyncio.Protocol):
    """Notes when the far end closes the connection; Claude Code sends no data back."""

    def __init__(self) -> None:
        self._closed = asyncio.get_running_loop().create_future()

    def connection_lost(self, exc: Exception | None) -> None:
        if not self._closed.done():
            self._closed.set_result(None)

    async def closes_within(self, seconds: float) -> bool:
        """True if the connection closed within seconds."""
        try:
            await asyncio.wait_for(asyncio.shield(self._closed), seconds)
        except TimeoutError:
            return False
        return True

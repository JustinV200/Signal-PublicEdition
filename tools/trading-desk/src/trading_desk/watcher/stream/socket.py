"""The websocket the stream runner talks through, and the real one (the websockets library).

The runner only needs send, recv and close, so tests drive it with a scripted fake. Keys
never go in the URL or headers (Alpaca takes them in the first frame), so a connection
error can't carry them.
"""

from collections.abc import Awaitable, Callable
from typing import Protocol

from websockets.asyncio.client import connect

# Seconds to open the connection; a hung handshake must not stall the watcher.
OPEN_TIMEOUT_S = 15.0


class Socket(Protocol):
    """One open websocket."""

    async def send(self, message: str) -> None:
        """Send a text frame."""
        ...

    async def recv(self) -> str | bytes:
        """The next frame. Raises when the connection closes."""
        ...

    async def close(self) -> None:
        """Close the connection."""
        ...


type Connect = Callable[[str], Awaitable[Socket]]


async def connect_websocket(url: str) -> Socket:
    """Open a real websocket to url (pings on, the library's defaults).

    Raises:
        OSError, TimeoutError, websockets.exceptions.WebSocketException: It couldn't open.
    """
    return await connect(url, open_timeout=OPEN_TIMEOUT_S)

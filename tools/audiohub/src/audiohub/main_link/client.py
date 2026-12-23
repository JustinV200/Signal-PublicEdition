"""audiohub's own client for the sessions daemon: NDJSON over loopback TCP, with a token.

Standalone on purpose (tools stay standalone): it speaks the daemon's wire format
(one JSON request line `{"op", "args", "token"}`, one reply line `{"ok", "result"}`
or `{"ok": false, "error"}`; see tools/sessions' ipc/README.md) without importing
that tool. A copy of tools/console's agents/client.py without the auto-start: the
console owns main and starts the daemon, so voice only says it can't reach main.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from audiohub.config import REPO_ROOT

LOOPBACK_HOST = "127.0.0.1"
DEFAULT_DAEMON_PORT = 8766
# The daemon writes its token to `.state/token` on the default port, `token-<port>` elsewhere.
SESSIONS_STATE_DIR = REPO_ROOT / "tools" / "sessions" / ".state"
TOKEN_FILE_NAME = "token"
MAX_LINE_BYTES = 1024 * 1024
CONNECT_TIMEOUT_S = 3.0
REPLY_TIMEOUT_S = 30.0
SUBSCRIBE_OP = "subscribe"


class DaemonError(RuntimeError):
    """The daemon can't be reached, refused the request or sent something unusable."""


class EventStream:
    """One open `subscribe` connection: iterate it for the daemon's event lines, then close it."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Wrap an acknowledged subscription; use `DaemonClient.subscribe` to make one."""
        self._reader = reader
        self._writer = writer

    async def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        """Yield each event line as a dict until the daemon ends the stream.

        Raises:
            DaemonError: A bad or over-long line, or the daemon dropped this subscriber.
        """
        while True:
            try:
                line = await self._reader.readline()
            except ValueError as error:  # readline's limit overrun
                raise DaemonError("the sessions daemon sent an over-long event line") from error
            except OSError as error:  # a connection reset
                raise DaemonError("the sessions daemon dropped the event stream") from error
            if not line:
                return
            try:
                event = json.loads(line)
            except ValueError as error:
                raise DaemonError("the sessions daemon sent a bad event line") from error
            if not isinstance(event, dict):
                raise DaemonError("the sessions daemon sent a bad event line")
            if event.get("ok") is False:  # an error line ends the stream
                raise DaemonError(str(event.get("error")))
            yield event

    def close(self) -> None:
        """Hang up; the daemon drops the subscription."""
        self._writer.close()


class DaemonClient:
    """Talks to the sessions daemon on its loopback port."""

    def __init__(self, state_dir: Path = SESSIONS_STATE_DIR, port: int = DEFAULT_DAEMON_PORT):
        """Set where the daemon lives.

        Args:
            state_dir: The sessions tool's state folder (holds the token file).
            port: The daemon's loopback port; tests point it at a fake daemon.
        """
        self._state_dir = state_dir
        self._port = port

    async def call(self, op: str, args: dict[str, Any] | None = None) -> Any:
        """Send one request on a fresh connection and return the daemon's result.

        Args:
            op: The daemon op, e.g. "send".
            args: Its arguments.

        Raises:
            DaemonError: The daemon isn't running, didn't reply, or refused the request.
        """
        reader, writer = await self._open(op, args)
        try:
            return await self._reply(reader)
        finally:
            writer.close()

    async def subscribe(self, client: str) -> EventStream:
        """Open the daemon's event stream; events published after this returns are on it.

        Args:
            client: Who is subscribing; the daemon knows "voice".

        Raises:
            DaemonError: As for `call`.
        """
        reader, writer = await self._open(SUBSCRIBE_OP, {"client": client})
        try:
            await self._reply(reader)
        except BaseException:
            writer.close()
            raise
        return EventStream(reader, writer)

    async def _open(
        self, op: str, args: dict[str, Any] | None
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Connect and send the request line."""
        name = TOKEN_FILE_NAME
        if self._port != DEFAULT_DAEMON_PORT:
            name = f"{TOKEN_FILE_NAME}-{self._port}"
        try:
            token = (self._state_dir / name).read_text(encoding="utf-8").strip()
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(LOOPBACK_HOST, self._port, limit=MAX_LINE_BYTES + 1),
                CONNECT_TIMEOUT_S,
            )
        except (OSError, TimeoutError) as error:
            raise DaemonError("the sessions daemon isn't running") from error
        except ValueError as error:  # an undecodable token file
            raise DaemonError("the sessions daemon's token file is unreadable") from error
        line = json.dumps({"op": op, "args": args or {}, "token": token}) + "\n"
        try:
            writer.write(line.encode("utf-8"))
            await writer.drain()
        except OSError as error:  # the daemon hung up (e.g. restarting)
            writer.close()
            raise DaemonError("the sessions daemon dropped the connection") from error
        return reader, writer

    async def _reply(self, reader: asyncio.StreamReader) -> Any:
        """One reply line's result, or DaemonError."""
        try:
            line = await asyncio.wait_for(reader.readline(), REPLY_TIMEOUT_S)
            reply = json.loads(line)
        except (OSError, TimeoutError, ValueError) as error:  # OSError: a connection reset
            raise DaemonError("the sessions daemon sent no usable reply") from error
        if not isinstance(reply, dict) or reply.get("ok") is not True:
            error = reply.get("error") if isinstance(reply, dict) else None
            raise DaemonError(str(error or "the sessions daemon refused the request"))
        return reply.get("result")

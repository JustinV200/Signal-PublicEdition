"""call_daemon and subscribe: an asyncio client for the sessions daemon.

call_daemon sends one request; the CLI and the MCP server use it. It opens one
connection per call: calls are rare and short, and a fresh connection can't
be left in a bad state. subscribe holds one connection open and yields the
daemon's event stream (spec 7.16).
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from claude_sessions.ipc.protocol import (
    LINE_END,
    MAX_LINE_BYTES,
    ProtocolError,
    decode_line,
    encode_request,
)

CONNECT_TIMEOUT_S = 3.0
# Every op answers quickly (start connects in the background), so a slow
# reply means the daemon is stuck.
REPLY_TIMEOUT_S = 30.0


class DaemonNotRunningError(ConnectionError):
    """Nothing is listening at the daemon's address."""


class DaemonRequestError(RuntimeError):
    """The daemon answered and refused the request; the message says why."""


@dataclass(frozen=True)
class DaemonEndpoint:
    """Where the daemon listens and the token its requests must carry.

    Attributes:
        host: The daemon's loopback address.
        port: The daemon's port (0 lets a server pick one).
        token: The secret from the daemon's token file.
    """

    host: str
    port: int
    token: str


async def call_daemon(endpoint: DaemonEndpoint, op: str, args: dict[str, Any] | None = None) -> Any:
    """Send one request and return the daemon's result.

    Args:
        endpoint: The daemon's address and token.
        op: The operation, e.g. "status".
        args: Its arguments (validated before sending).

    Returns:
        The decoded "result" of an ok reply.

    Raises:
        ProtocolError: The request is invalid, or the reply is malformed.
        PermissionModeError: A refused permission_mode was requested.
        DaemonNotRunningError: The daemon can't be reached.
        DaemonRequestError: The daemon refused the request.
        TimeoutError: The daemon didn't reply in time.
    """
    line = encode_request(op, args, endpoint.token)
    reader, writer = await _connect(endpoint)
    try:
        writer.write(line)
        await writer.drain()
        return _result_of(decode_line(await _read_reply(reader, REPLY_TIMEOUT_S)))
    finally:
        writer.close()


async def subscribe(endpoint: DaemonEndpoint, client: str) -> AsyncIterator[dict[str, Any]]:
    """Yield the daemon's event stream: the snapshot lines, then live events.

    Ends when the daemon closes the stream (it is shutting down). Closing the
    iterator (aclose, or leaving an `async for`) hangs up.

    Args:
        endpoint: The daemon's address and token.
        client: Who is subscribing: "console", "voice", "rcs" or "other".

    Yields:
        Event objects, each with a "type" (see daemon/events/README.md).

    Raises:
        ProtocolError, DaemonNotRunningError, TimeoutError: See call_daemon.
        DaemonRequestError: The daemon refused the subscribe, or dropped this
            subscriber for reading too slowly.
    """
    line = encode_request("subscribe", {"client": client}, endpoint.token)
    reader, writer = await _connect(endpoint)
    try:
        writer.write(line)
        await writer.drain()
        _result_of(decode_line(await _read_reply(reader, REPLY_TIMEOUT_S)))
        while (event := await _read_event(reader)) is not None:
            if "ok" in event:
                _result_of(event)  # Only an error line carries "ok": this raises.
            yield event
    finally:
        writer.close()


async def _connect(
    endpoint: DaemonEndpoint,
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Open a connection to the daemon, or raise DaemonNotRunningError."""
    host, port = endpoint.host, endpoint.port
    try:
        return await asyncio.wait_for(
            asyncio.open_connection(host, port, limit=MAX_LINE_BYTES + 1), CONNECT_TIMEOUT_S
        )
    except (ConnectionRefusedError, TimeoutError) as error:
        raise DaemonNotRunningError(
            f"the sessions daemon isn't running on {host}:{port}"
        ) from error


async def _read_event(reader: asyncio.StreamReader) -> dict[str, Any] | None:
    """The next event, or None once the daemon has ended the stream.

    Events can be minutes apart, so there is no timeout.

    Raises:
        ProtocolError: A line is cut short, too long or not a JSON object.
    """
    try:
        return decode_line(await reader.readuntil(LINE_END))
    except asyncio.IncompleteReadError as eof:
        if eof.partial:
            raise ProtocolError("the daemon cut an event line short") from eof
        return None
    except asyncio.LimitOverrunError as error:
        raise ProtocolError(f"an event is longer than {MAX_LINE_BYTES} bytes") from error


async def _read_reply(reader: asyncio.StreamReader, timeout_s: float) -> bytes:
    """One reply line, waiting at most timeout_s.

    Raises:
        ProtocolError: The daemon closed the connection first, or the line is too long.
        TimeoutError: No line in time.
    """
    try:
        return await asyncio.wait_for(reader.readuntil(LINE_END), timeout_s)
    except asyncio.IncompleteReadError as error:
        raise ProtocolError("the daemon closed the connection without a reply") from error
    except asyncio.LimitOverrunError as error:
        raise ProtocolError(f"the daemon's reply is longer than {MAX_LINE_BYTES} bytes") from error


def _result_of(reply: dict[str, Any]) -> Any:
    """The result of an ok reply; raise DaemonRequestError for an error reply."""
    if reply.get("ok") is True:
        return reply.get("result")
    if reply.get("ok") is False:
        raise DaemonRequestError(str(reply.get("error") or "the daemon refused the request"))
    raise ProtocolError('the reply has no boolean "ok"')

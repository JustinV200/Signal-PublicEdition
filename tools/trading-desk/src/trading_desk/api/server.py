"""The daemon's HTTP/1.1 API server: 127.0.0.1 only, one request per connection, JSON replies.

Copied from analysis-chamber's daemon/api/server.py (standalone-tools rule). A malformed
request gets no reply at all, the connection is just closed; a missing or wrong token gets
401 with no body, then closed (coding rule 7). An authenticated request gets 200 with the
result, 404 with {"error"} for an unknown route or book, or 500 when something unexpected
broke (logged with its traceback; the text stays in the log, whose secrets are masked).
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any

from trading_desk.api.request import (
    MAX_LINE_BYTES,
    BadRequest,
    Request,
    Unauthorized,
    read_request,
)
from trading_desk.api.routes import ApiError, ApiHandlers, dispatch
from trading_desk.api.state_file import LOOPBACK_HOST

logger = logging.getLogger(__name__)

# Time a client gets to send its whole request.
REQUEST_READ_TIMEOUT_S = 10.0


@dataclass
class ApiServer:
    """The listening server plus its in-flight connection handlers.

    Attributes:
        server: The asyncio server.
        handlers: Handler tasks still running (a /books read can take a few seconds).
    """

    server: asyncio.Server
    handlers: set[asyncio.Task[None]] = field(default_factory=set)

    @property
    def address(self) -> tuple[str, int]:
        """The (host, port) it listens on."""
        host, port = self.server.sockets[0].getsockname()[:2]
        return host, port

    async def close(self) -> None:
        """Stop listening and cancel in-flight handlers (Python 3.12 has no close_clients)."""
        self.server.close()
        handlers = list(self.handlers)
        for task in handlers:
            task.cancel()
        await asyncio.gather(*handlers, return_exceptions=True)
        await self.server.wait_closed()


async def start_server(routes: ApiHandlers, token: str) -> ApiServer:
    """Listen on a random free loopback port.

    Args:
        routes: Carry out the requests.
        token: The bearer token every request must carry.

    Returns:
        The running ApiServer.

    Raises:
        OSError: The port couldn't be bound.
    """
    expected = token.encode("ascii")
    handlers: set[asyncio.Task[None]] = set()

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        handlers.add(task)
        try:
            await _serve_one(routes, expected, reader, writer)
        finally:
            handlers.discard(task)
            writer.close()

    server = await asyncio.start_server(handle, LOOPBACK_HOST, 0, limit=MAX_LINE_BYTES)
    return ApiServer(server, handlers)


async def _serve_one(
    routes: ApiHandlers, token: bytes, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
) -> None:
    """Read one request and write its reply (or nothing, for a malformed one)."""
    try:
        request = await asyncio.wait_for(read_request(reader, token), REQUEST_READ_TIMEOUT_S)
    except Unauthorized as error:
        logger.warning("refused a request: %s", error)
        await _write(writer, HTTPStatus.UNAUTHORIZED, b"")
        return
    except (BadRequest, TimeoutError, asyncio.IncompleteReadError, ConnectionError) as error:
        logger.warning("dropped a bad request: %s", error)
        return
    status, reply = await _reply(routes, request)
    await _write(writer, status, json.dumps(reply).encode("utf-8"))


async def _reply(routes: ApiHandlers, request: Request) -> tuple[HTTPStatus, dict[str, Any]]:
    """The route's status and JSON body."""
    try:
        return HTTPStatus.OK, await dispatch(routes, request)
    except ApiError as error:
        return error.status, {"error": str(error)}
    except Exception:
        # The text isn't sent back: it could quote a broker URL; the log masks secrets.
        logger.exception("API %s %s failed", request.method, "/".join(request.segments))
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal error (see daemon.log)"}


async def _write(writer: asyncio.StreamWriter, status: HTTPStatus, payload: bytes) -> None:
    """Send one response and leave the connection to be closed."""
    head = (
        f"HTTP/1.1 {status.value} {status.phrase}\r\n"
        "Content-Type: application/json\r\n"
        f"Content-Length: {len(payload)}\r\n"
        "Connection: close\r\n\r\n"
    )
    try:
        writer.write(head.encode("ascii") + payload)
        await writer.drain()
    except ConnectionError:
        logger.warning("client left before the reply")

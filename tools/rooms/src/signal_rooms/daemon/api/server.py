"""The rooms daemon's HTTP/1.1 server: 127.0.0.1 only, one request per connection, JSON replies.

A copy of tools/analysis-chamber's daemon/api/server.py, pointed at the route table. A
malformed or unauthenticated request gets no reply at all; the connection is just closed (coding
rule 7). An authenticated request gets 200, 400 with {"error"} when the route refuses it, 403
when the CLI token calls a console-only route, or 500 when something unexpected broke (logged
with its traceback, the message not echoed). Two tokens: one for the CLI, one for the console.
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from http import HTTPStatus

from signal_rooms.daemon.api.request import MAX_LINE_BYTES, BadRequest, Request, read_request
from signal_rooms.daemon.api.route_slots import RouteSlots
from signal_rooms.daemon.api.route_table import (
    build_route_table,
    discover_route_modules,
    dispatch,
)
from signal_rooms.daemon.api.route_types import Caller, CallerRefused, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.daemon.state_file import LOOPBACK_HOST

logger = logging.getLogger(__name__)

# Time a client gets to send its whole request; the reply may take longer (a hello).
REQUEST_READ_TIMEOUT_S = 30.0


@dataclass(frozen=True)
class Tokens:
    """The daemon's two bearer tokens (ASCII text): one for the CLI, one for the console."""

    cli: str
    console: str


@dataclass(frozen=True)
class _Api:
    """What every request is answered with."""

    table: dict[str, Route]
    context: DaemonContext
    slots: RouteSlots


@dataclass
class ApiServer:
    """The listening server plus its in-flight connection handlers."""

    server: asyncio.Server
    handlers: set[asyncio.Task[None]] = field(default_factory=set)

    @property
    def port(self) -> int:
        """The loopback port it listens on."""
        return self.server.sockets[0].getsockname()[1]

    async def close(self) -> None:
        """Stop listening and cancel in-flight handlers (Python 3.12 has no close_clients)."""
        self.server.close()
        handlers = list(self.handlers)
        for task in handlers:
            task.cancel()
        await asyncio.gather(*handlers, return_exceptions=True)
        await self.server.wait_closed()


async def start_server(
    context: DaemonContext, tokens: Tokens, table: dict[str, Route] | None = None
) -> ApiServer:
    """Listen on a random free loopback port; every request must carry one of `tokens`.

    It also replaces the running loop's default thread pool with one sized for the routes.

    Args:
        context: What the route handlers get.
        tokens: The CLI and console tokens.
        table: The routes; None discovers every module in `daemon/api/routes/`.

    Raises:
        RouteTableError: A discovered route module is bad (when `table` is None).
    """
    table = build_route_table(discover_route_modules()) if table is None else table
    expected = {
        Caller.CLI: tokens.cli.encode("ascii"),
        Caller.CONSOLE: tokens.console.encode("ascii"),
    }
    handlers: set[asyncio.Task[None]] = set()
    api = _Api(table, context, RouteSlots(table))
    # As the loop's default pool, asyncio.run still waits for running handlers on shutdown.
    asyncio.get_running_loop().set_default_executor(api.slots.make_pool())

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        handlers.add(task)
        try:
            await _serve_one(api, expected, reader, writer)
        finally:
            handlers.discard(task)
            writer.close()

    server = await asyncio.start_server(handle, LOOPBACK_HOST, 0, limit=MAX_LINE_BYTES)
    return ApiServer(server, handlers)


async def _serve_one(
    api: _Api,
    tokens: dict[Caller, bytes],
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
) -> None:
    try:
        request = await asyncio.wait_for(read_request(reader, tokens), REQUEST_READ_TIMEOUT_S)
    except (BadRequest, TimeoutError, asyncio.IncompleteReadError, ConnectionError) as error:
        logger.warning("dropped a bad request: %s", error)
        return
    status, reply = await _reply(api, request)
    payload = json.dumps(reply).encode("utf-8")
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
        logger.warning("client left before the %s reply", request.path)


async def _reply(api: _Api, request: Request) -> tuple[HTTPStatus, dict]:
    try:
        return HTTPStatus.OK, await dispatch(api.table, api.context, request, api.slots)
    except ServiceError as error:
        return HTTPStatus.BAD_REQUEST, {"error": str(error)}
    except CallerRefused:
        return HTTPStatus.FORBIDDEN, {"error": "this needs the Signal console"}
    except Exception:
        logger.exception("%s failed", request.path)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal error (see daemon.log)"}

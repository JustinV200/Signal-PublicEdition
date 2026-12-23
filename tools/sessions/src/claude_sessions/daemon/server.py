"""DaemonServer: the loopback-only TCP server that answers IPC requests for the SessionManager.

One JSON request line in, one JSON reply line out, any number per
connection. A subscribe request instead turns the connection into an event
stream (daemon.events.feed_subscription) until either side ends it. Every
request must carry the daemon's token, which the server writes to its token
file only after it has bound the port. A second daemon
that loses the race for the port therefore never replaces the live daemon's
token. A line that is
malformed or unauthenticated (an HTTP request from a web page, say) gets one
error reply and the connection is closed, so nothing after it is read. Lines
are capped at ipc.MAX_LINE_BYTES and idle connections are dropped. Refused
operations become error replies; anything unexpected is logged with its
traceback and reported as an internal error, so one bad request never takes
the daemon down.
"""

import asyncio
import ipaddress
import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Self

from claude_sessions.approvals import ApprovalRouter, PermissionModeError
from claude_sessions.daemon.dispatch import dispatch
from claude_sessions.daemon.events import CONSOLE_CLIENT, Subscription, feed_subscription
from claude_sessions.daemon.manager import SessionManager
from claude_sessions.daemon.questions import QuestionError
from claude_sessions.daemon.session import SessionError
from claude_sessions.ipc import (
    LINE_END,
    MAX_LINE_BYTES,
    ProtocolError,
    encode_error,
    encode_ok,
    parse_request,
)
from claude_sessions.models import ModelRefused
from claude_sessions.repos.worktrees import WorktreeError
from claude_sessions.tokens import create_token_file

logger = logging.getLogger(__name__)

IDLE_TIMEOUT_S = 60.0

# Refusals whose message is meant for an authenticated caller; the connection stays open.
_REFUSALS = (SessionError, PermissionModeError, WorktreeError, QuestionError, ModelRefused)


@dataclass(frozen=True)
class ListenSpec:
    """Where the daemon listens and where it publishes its token.

    Attributes:
        host: A loopback IPv4 address; anything else is refused.
        port: TCP port; 0 picks a free one (see DaemonServer.port).
        token_file: Gets a fresh token once the port is bound (config.daemon_token_file).
    """

    host: str
    port: int
    token_file: Path


@dataclass(frozen=True)
class _Reply:
    """What to do with one request line.

    Attributes:
        line: The reply line to write.
        keep_open: Whether to read another request afterwards.
        subscription: Set for subscribe: stream it after the reply; the
            connection then ends with the stream.
    """

    line: bytes
    keep_open: bool = True
    subscription: Subscription | None = None


class DaemonServer:
    """Serves the daemon protocol on a loopback address."""

    def __init__(
        self,
        manager: SessionManager,
        listen: ListenSpec,
        on_shutdown: Callable[[], None],
        approvals: ApprovalRouter | None = None,
    ) -> None:
        """Configure the server; start() (or `async with`) begins listening.

        Args:
            manager: Runs the operations.
            listen: The address to bind and the token file to write after binding.
            on_shutdown: Called when a client sends the shutdown op.
            approvals: What the approvals ops act on; serve() always passes it.

        Raises:
            ValueError: The host isn't a loopback IPv4 address.
        """
        _require_loopback(listen.host)
        self._manager = manager
        self._listen = listen
        self._on_shutdown = on_shutdown
        self._approvals = approvals
        self._token = ""
        self._server: asyncio.Server | None = None
        # Streams being fed; close() ends them, as the server can't close with them open.
        self._subscriptions: set[Subscription] = set()
        # Every open connection, for the same reason.
        self._writers: set[asyncio.StreamWriter] = set()

    @property
    def port(self) -> int:
        """The port actually listened on.

        Raises:
            RuntimeError: The server isn't started.
        """
        if self._server is None:
            raise RuntimeError("DaemonServer isn't started")
        return self._server.sockets[0].getsockname()[1]

    async def bind(self) -> None:
        """Take the port without publishing a token or accepting connections yet.

        serve() binds first and loads the sessions file only once it holds the
        port, so a daemon that loses the race never rewrites the live one's file.

        Raises:
            OSError: The port is in use (another daemon is probably running).
        """
        if self._server is not None:
            return
        self._server = await asyncio.start_server(
            self._serve_connection,
            self._listen.host,
            self._listen.port,
            limit=MAX_LINE_BYTES,
            start_serving=False,
        )

    async def start(self) -> None:
        """Bind (unless bind() already did), publish a fresh token, then accept connections.

        Raises:
            OSError: The port is in use (another daemon is probably running; its
                token file is left alone), or the token file can't be written.
        """
        await self.bind()
        try:
            self._token = create_token_file(self._listen.token_file)
        except OSError:
            await self.close()
            raise
        await self._server.start_serving()
        logger.info("Sessions daemon listening on %s:%d", self._listen.host, self.port)

    async def close(self) -> None:
        """Stop listening and end every event stream and connection. Safe to call twice.

        Off Windows a connection a client left open is closed too (replies already written
        still go out): wait_closed would otherwise sit out its IDLE_TIMEOUT_S.
        """
        if self._server is None:
            return
        for subscription in list(self._subscriptions):
            subscription.close()
        if sys.platform != "win32":
            for writer in list(self._writers):
                writer.close()
        self._server.close()
        await self._server.wait_closed()
        self._server = None

    async def __aenter__(self) -> Self:
        """Start the server for an `async with` block."""
        await self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the server when the block ends."""
        await self.close()

    async def _serve_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Answer request lines until EOF, a bad line, an oversized line or idle timeout."""
        self._writers.add(writer)
        try:
            while line := await asyncio.wait_for(_read_line(reader), IDLE_TIMEOUT_S):
                reply = await self._reply_to(line)
                if reply.subscription is not None:
                    await self._stream(reply, reader, writer)
                    break
                writer.write(reply.line)
                await writer.drain()
                if not reply.keep_open:
                    break
        except asyncio.LimitOverrunError:
            writer.write(encode_error(f"request is longer than {MAX_LINE_BYTES} bytes"))
        except TimeoutError:
            logger.debug("Closing idle IPC connection")
        except ConnectionError as error:
            logger.debug("IPC client went away: %s", error)
        finally:
            self._writers.discard(writer)
            writer.close()

    async def _stream(
        self, reply: _Reply, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Send a subscribe's reply, then feed its subscription until it ends; always closes it."""
        subscription = reply.subscription
        self._subscriptions.add(subscription)
        try:
            writer.write(reply.line)
            await writer.drain()
            await feed_subscription(subscription, reader, writer)
        finally:
            subscription.close()
            self._subscriptions.discard(subscription)
            self._note_console_gone()

    def _note_console_gone(self) -> None:
        """With no console connected nobody sees its cards, so requests go to the dialog at once.

        A console that stopped can't say so itself, and its last "present" would count for 90 s.
        """
        if self._approvals and all(s.client != CONSOLE_CLIENT for s in self._subscriptions):
            self._approvals.presence.report(False)

    async def _reply_to(self, line: bytes) -> _Reply:
        """Run one request line; return its reply and what happens to the connection next."""
        try:
            request = parse_request(line, self._token)
        except ProtocolError as error:
            # Malformed or unauthenticated: answer once and hang up.
            logger.warning("Rejected IPC line and closed the connection: %s", error)
            return _Reply(encode_error(str(error)), keep_open=False)
        except PermissionModeError as error:
            # Authenticated, well-formed, but asks for a refused mode such as bypassPermissions.
            logger.info("Refused IPC request: %s", error)
            return _Reply(encode_error(str(error)))
        # Asked before the op runs, which may remove the agent.
        is_private = self._manager.is_about_private(request.op, request.args)
        try:
            result = await dispatch(self._manager, request, self._on_shutdown, self._approvals)
        except _REFUSALS as error:
            logger.info("Refused IPC request: %s", "(private)" if is_private else error)
            return _Reply(encode_error(str(error)))
        except Exception as error:
            logger.error("IPC request failed unexpectedly", exc_info=not is_private)
            return _Reply(encode_error(f"internal error in the sessions daemon: {error}"))
        if isinstance(result, Subscription):
            return _Reply(encode_ok({"client": result.client}), subscription=result)
        return _Reply(encode_ok(result))


async def _read_line(reader: asyncio.StreamReader) -> bytes:
    """One newline-terminated line; b"" at EOF (a final line without newline still counts)."""
    try:
        return await reader.readuntil(LINE_END)
    except asyncio.IncompleteReadError as eof:
        return eof.partial


def _require_loopback(host: str) -> None:
    """Refuse any bind address other than IPv4 loopback (127.0.0.0/8)."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError as error:
        raise ValueError(f"the daemon binds a loopback IPv4 address only, got {host!r}") from error
    if address.version != 4 or not address.is_loopback:
        raise ValueError(f"the daemon binds a loopback IPv4 address only, got {host!r}")

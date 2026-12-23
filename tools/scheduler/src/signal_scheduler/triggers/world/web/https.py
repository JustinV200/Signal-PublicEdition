"""The real network for the web fetcher: DNS lookup and one pinned https request.

`request` connects to the target's checked address itself (never to the name, so the
OS can't resolve it again to somewhere else), does TLS with the name for SNI and the
certificate check, and reports the socket's real peer address for fetch.py to check.
No proxy is used (http.client ignores proxy settings). The whole request (connect, TLS,
headers, body) is under one wall-clock deadline: a watchdog timer shuts the socket down
when it passes, so a server dripping bytes can't stall the caller. The body is read one
`recv` at a time and refused past the size cap.
"""

import contextlib
import http.client
import socket
import ssl
import threading
import time

from signal_scheduler.triggers.world.common import WorldError
from signal_scheduler.triggers.world.web.address import WebRefused
from signal_scheduler.triggers.world.web.fetch import Response, Target

CHUNK_BYTES = 64 * 1024
USER_AGENT = "Signal-scheduler/1 (page change check)"


def resolve(host: str, port: int) -> list[str]:
    """Every address `host` resolves to, in the resolver's order, without repeats.

    Raises:
        OSError: The lookup failed.
    """
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


class _PinnedHttps(http.client.HTTPSConnection):
    """An https connection to a fixed, already checked address."""

    def __init__(self, target: Target, timeout: float) -> None:
        super().__init__(
            target.host, target.port, timeout=timeout, context=ssl.create_default_context()
        )
        self._address = target.address
        self.raw: socket.socket | None = None

    def connect(self) -> None:
        self.raw = socket.create_connection((self._address, self.port), self.timeout)
        self.sock = self._context.wrap_socket(self.raw, server_hostname=self.host)

    def abort(self) -> None:
        """Shut the socket down from another thread, waking any blocked read."""
        # Once TLS starts, wrap_socket detaches `raw`, so cut the wrapped socket instead.
        sock = self.sock or self.raw
        if sock is None:
            return
        # Shutdown alone wakes the reader; closing here could race an fd reuse. The
        # request's own thread closes the connection.
        with contextlib.suppress(OSError):  # already closed
            sock.shutdown(socket.SHUT_RDWR)


def request(target: Target) -> Response:
    """GET target.path from target.address.

    Raises:
        WebRefused: Over the deadline or the size cap.
        WorldError: It couldn't connect, TLS failed or the reply was broken.
    """
    connection = _PinnedHttps(target, _remaining(target))
    watchdog = threading.Timer(_remaining(target), connection.abort)
    watchdog.daemon = True
    watchdog.start()
    try:
        connection.request(
            "GET",
            target.path,
            headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
        )
        peer = str(connection.sock.getpeername()[0])
        reply = connection.getresponse()
        body = _read_capped(reply, connection, target)
        return Response(
            reply.status,
            reply.getheader("Location"),
            reply.getheader("Content-Type") or "",
            body,
            peer,
        )
    except (OSError, http.client.HTTPException) as error:
        # A socket timeout is the deadline firing, even if the clock reads just short of it.
        if isinstance(error, TimeoutError) or time.monotonic() >= target.deadline:
            raise WebRefused("the page took too long") from error
        raise WorldError(f"couldn't fetch the page: {error}") from error
    finally:
        watchdog.cancel()
        connection.close()


def _read_capped(
    reply: http.client.HTTPResponse, connection: _PinnedHttps, target: Target
) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        # Each read may wait only for what's left of the fetch, so a slow drip can't stall.
        connection.sock.settimeout(_remaining(target))
        chunk = reply.read1(CHUNK_BYTES)
        if not chunk:
            _remaining(target)  # a watchdog shutdown looks like a clean end: refuse it
            return b"".join(chunks)
        total += len(chunk)
        if total > target.max_bytes:
            raise WebRefused(f"the page is over {target.max_bytes:,} bytes")
        chunks.append(chunk)


def _remaining(target: Target) -> float:
    left = target.deadline - time.monotonic()
    if left <= 0:
        raise WebRefused("the page took too long")
    return left

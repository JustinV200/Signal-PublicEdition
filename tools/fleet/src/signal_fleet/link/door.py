"""The new PC's HTTP door on 127.0.0.1, which Tailscale publishes while the command runs.

Every request passes, in this order: Host, Tailscale's login header, no Origin, a known route,
and (except hello and pair) the paired session. A refusal closes the connection.
"""

import json
import logging
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from signal_fleet.errors import FleetError, OutOfSpace
from signal_fleet.link.pairing import PROTOCOL, Gate
from signal_fleet.link.routes import MAX_JSON, MAX_LISTING, Part, Request, Routes
from signal_fleet.link.tailscale import SERVE_PORT, Me, Net

log = logging.getLogger("fleet.door")

HELLO = ("GET", "/v1/hello")
PAIR = ("POST", "/v1/pair")
ROUTES = {
    HELLO,
    PAIR,
    ("POST", "/v1/start"),
    ("POST", "/v1/listing"),
    ("POST", "/v1/files"),
    ("POST", "/v1/bundle"),
    ("POST", "/v1/secret/rooms"),
    ("POST", "/v1/secret/accounts"),
    ("POST", "/v1/ready"),
    ("POST", "/v1/release"),
    ("POST", "/v1/cancel"),
}
# Files and bundles are as big as they are; each is checked against the list.
UNBOUNDED = ("/v1/files", "/v1/bundle")
READ_TIMEOUT_S = 60


class Door:
    """What the handler needs: who may come in, and what their requests do."""

    def __init__(self, me: Me, gate: Gate, routes: Routes, head: str) -> None:
        """`head` is this checkout's commit, which the old PC compares with its own."""
        self.me, self.gate, self.routes, self.head = me, gate, routes, head
        self.changes = threading.Lock()  # one state change at a time

    def hello(self) -> dict:
        return {
            "protocol": PROTOCOL,
            "nonce": self.gate.hello(),
            "name": self.me.name,
            "platform": sys.platform,
            "head": self.head,
        }


@contextmanager
def serving(door: Door) -> Iterator[int]:
    """Listen on a free 127.0.0.1 port, which this yields; nothing is published."""
    server = _Server(("127.0.0.1", 0), _Handler)
    server.door = door
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1})
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@contextmanager
def open_door(net: Net, door: Door) -> Iterator[None]:
    """The door, published on the tailnet for as long as this is open."""
    with serving(door) as port, net.publish(port):
        yield


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    door: Door

    def handle_error(self, request, client_address) -> None:
        # A dropped link lands here; the traceback would only alarm.
        log.info("a connection ended early (%s)", type(sys.exception()).__name__)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = READ_TIMEOUT_S

    def do_GET(self) -> None:
        self._serve()

    def do_POST(self) -> None:
        self._serve()

    def _serve(self) -> None:
        door = self.server.door
        route = (self.command, self.path)
        refusal = self._refusal(door, route)
        if refusal:
            self._answer(refusal, {"error": "refused"}, close=True)
            return
        if route == HELLO:
            self._answer(200, door.hello())
            return
        length = self.headers.get("Content-Length", "")
        limit = {"/v1/listing": MAX_LISTING}.get(self.path, MAX_JSON)
        if not length.isdecimal() or (self.path not in UNBOUNDED and int(length) > limit):
            self._answer(413, {"error": "too big"}, close=True)
            return
        body = Part(self.rfile, int(length))
        if route == PAIR:
            self._pair(door, body)
            return
        with door.changes:
            self._run(door, body)

    def _refusal(self, door: Door, route: tuple[str, str]) -> int | None:
        if self.headers.get("Host") != f"{door.me.dns_name}:{SERVE_PORT}":
            return 403
        # Serve sets this itself and drops a client's own; tagged devices get none.
        if self.headers.get("Tailscale-User-Login") != door.me.login:
            return 403
        if self.headers.get("Origin") is not None:
            return 403
        if route not in ROUTES:
            return 404
        if route not in (HELLO, PAIR) and not door.gate.admits(self.headers.get("X-Fleet-Session")):
            return 403
        return None

    def _pair(self, door: Door, body: Part) -> None:
        try:
            sent = json.loads(body.read())
            proof = door.gate.pair(str(sent["nonce"]), str(sent["proof"]))
        except (ValueError, KeyError, TypeError):
            proof = None
        if proof is None:
            self._answer(403, {"error": "wrong code"}, close=True)
            return
        self._answer(200, {"proof": proof})

    def _run(self, door: Door, body: Part) -> None:
        headers = {name.lower(): value for name, value in self.headers.items()}
        try:
            answer = door.routes.handlers[self.path](Request(body, headers))
        except FleetError as error:
            status = 507 if isinstance(error, OutOfSpace) else 409
            body.drain()
            self._answer(status, {"error": str(error)}, close=True)
        except Exception as error:  # the old PC must hear something, whatever broke
            # The type only: a message could quote a secret.
            log.error("%s failed: %s", self.path, type(error).__name__)
            body.drain()
            words = f"the new PC failed ({type(error).__name__}); its log has the request"
            self._answer(500, {"error": words}, close=True)
        else:
            self._answer(200, answer)

    def _answer(self, status: int, value: dict, close: bool = False) -> None:
        data = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        if close:
            self.send_header("Connection", "close")  # also sets close_connection
        self.end_headers()
        self.wfile.write(data)

    def log_request(self, code="-", size="-") -> None:
        path = self.path if (self.command, self.path) in ROUTES else "(unknown)"
        log.info("%s %s %s", self.command, path, int(code))

    def log_message(self, format, *args) -> None:
        """Nothing else is logged: the standard messages quote what the client sent."""

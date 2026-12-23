"""A stub loopback server with canned replies, standing in for the sidecar's control API."""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from signal_rooms.sidecar import HttpSidecarLink


class Stub:
    """Canned (status, body) per path, and every request body the stub received."""

    def __init__(self) -> None:
        self.replies: dict[str, tuple[int, dict]] = {}
        self.bodies: dict[str, dict] = {}


@contextmanager
def serve_stub() -> Iterator[tuple[HttpSidecarLink, Stub]]:
    """Run the stub and yield a real client pointed at it, plus the stub's state."""
    state = Stub()

    class Handler(BaseHTTPRequestHandler):
        def _answer(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                state.bodies[self.path] = json.loads(self.rfile.read(length))
            status, reply = state.replies[self.path]
            raw = json.dumps(reply).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        do_GET = do_POST = _answer

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield HttpSidecarLink(server.server_address[1], "token"), state
    finally:
        server.shutdown()
        server.server_close()

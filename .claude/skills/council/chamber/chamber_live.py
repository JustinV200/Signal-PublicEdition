"""chamber_live.py: the local server behind `show.py --live`.

Serves three things on 127.0.0.1 while a council runs: the chamber page, the
transcript the page polls, and the floor where the owner's typed remarks land
(appended to floor.jsonl for the council session to pick up).
"""

from __future__ import annotations

import hmac
import json
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from chamber_page import TRANSCRIPT_NAME, build_page

HOST = "127.0.0.1"
FLOOR_NAME = "floor.jsonl"
MAX_FLOOR_BYTES = 4096
# A custom header, so a cross-site page can't send it without a CORS preflight
# (which this server never answers).
TOKEN_HEADER = "X-Council-Token"
SOCKET_TIMEOUT_S = 10
# How much of a refused POST body is read and thrown away before replying.
# Closing with unread bytes makes Windows reset the socket, and the client
# sees a connection error instead of the status.
MAX_DRAIN_BYTES = 64 * 1024


def append_floor_remark(folder: Path, text: str) -> None:
    """Append one gallery remark to `<folder>/floor.jsonl` as `{"ts", "text"}`."""
    line = json.dumps(
        {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "text": text}
    )
    with (folder / FLOOR_NAME).open("a", encoding="utf-8") as floor:
        floor.write(line + "\n")


def make_handler(
    folder: Path, token: str, citizen_name: str | None = None
) -> type[BaseHTTPRequestHandler]:
    """Build the request handler class for one council folder and run token.

    citizen_name is the gallery label the page shows (see chamber_page.build_page).

    The token is per run and only the served page needs it, so it is embedded
    in the page and not written to a state file (codingrules section 7).
    """
    page = build_page(None, token, citizen_name).encode("utf-8")

    class ChamberHandler(BaseHTTPRequestHandler):
        """GET / (page), GET /transcript.json, POST /floor. Nothing else.

        Everything but the page itself needs the run token the page carries.
        """

        timeout = SOCKET_TIMEOUT_S

        def log_message(self, format: str, *args: object) -> None:
            """Stay quiet: the council session runs this in the background."""

        def _reply(
            self, status: HTTPStatus, body: bytes = b"", content_type: str = "text/plain"
        ) -> None:
            """Send one complete response and close the connection."""
            self.close_connection = True
            self.send_response(status)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _is_local_host(self) -> bool:
            """True when the Host header names this server (blocks DNS rebinding)."""
            port = self.server.server_address[1]
            return self.headers.get("Host", "") in (f"{HOST}:{port}", f"localhost:{port}")

        def _has_token(self) -> bool:
            """True when the request carries this run's token (constant-time compare)."""
            sent_token = self.headers.get(TOKEN_HEADER, "")
            return hmac.compare_digest(sent_token.encode(), token.encode())

        def do_GET(self) -> None:
            """Serve the page, or the current transcript to a caller holding the token."""
            if not self._is_local_host():
                self._reply(HTTPStatus.FORBIDDEN, b"forbidden")
            elif self.path == "/":
                self._reply(HTTPStatus.OK, page, "text/html")
            elif self.path != "/" + TRANSCRIPT_NAME:
                self._reply(HTTPStatus.NOT_FOUND, b"not found")
            elif not self._has_token():
                self._reply(HTTPStatus.FORBIDDEN, b"forbidden")
            else:
                self._send_transcript()

        def _send_transcript(self) -> None:
            """Send transcript.json as it is on disk right now."""
            try:
                body = (folder / TRANSCRIPT_NAME).read_bytes()
            except OSError:
                # Missing or mid-rewrite; the page just polls again.
                self._reply(HTTPStatus.NOT_FOUND, b"no transcript yet")
                return
            self._reply(HTTPStatus.OK, body, "application/json")

        def _refuse_post(self, status: HTTPStatus, body: bytes) -> None:
            """Drain the unread POST body (capped), then reply with the error."""
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length > 0:
                self.rfile.read(min(length, MAX_DRAIN_BYTES))
            self._reply(status, body)

        def do_POST(self) -> None:
            """Take one gallery remark: token first, then size, then shape."""
            if self.path != "/floor":
                self._refuse_post(HTTPStatus.NOT_FOUND, b"not found")
                return
            if not self._is_local_host() or not self._has_token():
                self._refuse_post(HTTPStatus.FORBIDDEN, b"forbidden")
                return
            text = self._read_remark()
            if text is None:
                return
            append_floor_remark(folder, text)
            self._reply(HTTPStatus.OK, b'{"ok": true}', "application/json")

        def _read_remark(self) -> str | None:
            """Read and validate the POST body. Replies with the error and returns None if bad."""
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self._reply(HTTPStatus.LENGTH_REQUIRED, b"Content-Length required")
                return None
            if length < 0 or length > MAX_FLOOR_BYTES:
                self._refuse_post(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, b"remark too long")
                return None
            try:
                text = json.loads(self.rfile.read(length))["text"]
            except (ValueError, TypeError, KeyError, RecursionError):
                # RecursionError: a body of deeply nested brackets, still just a bad body.
                text = None
            if not isinstance(text, str) or not text.strip():
                self._reply(HTTPStatus.BAD_REQUEST, b'body must be JSON {"text": "..."}')
                return None
            return text.strip()

    return ChamberHandler


def make_server(folder: Path, token: str, citizen_name: str | None = None) -> ThreadingHTTPServer:
    """Create (but don't start) the chamber server on 127.0.0.1 with a free port."""
    server = ThreadingHTTPServer((HOST, 0), make_handler(folder, token, citizen_name))
    server.daemon_threads = True
    return server

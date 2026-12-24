"""A stand-in local model server on 127.0.0.1: /v1/models and streamed chat.

    with StandIn(["m1"], {"hello": "hi", "list files": Call("shell", {"command": "ls"})}) as server:
        server.url, server.requests

It can also pretend to be Ollama or LM Studio (support.local_kinds).
The reply follows the last user message; after a tool result it is "Done.".
"""

import json
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from support.local_kinds import LmStudio, Ollama

UNSCRIPTED, AFTER_TOOL = "OK.", "Done."


@dataclass(frozen=True)
class Call:
    """A tool call the model makes."""

    name: str
    arguments: Mapping


class StandIn:
    """The server, running in a thread while the `with` block is open.

    Attributes:
        requests: (path, JSON body or None) of every request, in order.
        replies: path -> (status, headers, body) that replaces the usual answer.
        delays: path -> seconds to wait before answering.
    """

    def __init__(
        self,
        models: Sequence[str] = ("stand-in",),
        script: Mapping[str, str | Call] | None = None,
        kind: Ollama | LmStudio | None = None,
    ) -> None:
        self.models = list(models)
        self.script = dict(script or {})
        self.kind = kind
        self.requests: list[tuple[str, dict | None]] = []
        self.askers: list[str | None] = []  # what each request says of the agent behind it
        self.replies: dict[str, tuple[int, Mapping[str, str], bytes]] = {}
        self.delays: dict[str, float] = {}

    def __enter__(self) -> "StandIn":
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(self))
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        threading.Thread(target=self._server.serve_forever, args=(0.05,), daemon=True).start()
        return self

    def __exit__(self, *error: object) -> None:
        self._server.shutdown()
        self._server.server_close()

    def answer(self, path: str, body: dict | None) -> dict | None:
        """The JSON reply to a request other than a chat, or None for 404."""
        if path == "/v1/models":
            return {"object": "list", "data": [{"id": m, "object": "model"} for m in self.models]}
        return None if self.kind is None else self.kind.answer(path, body, self.models)

    def turn(self, body: dict) -> str | Call:
        """What the model says to this chat request."""
        messages = body.get("messages") or []
        if messages and messages[-1].get("role") == "tool":
            return AFTER_TOOL
        asked = next((m for m in reversed(messages) if m.get("role") == "user"), {})
        content = asked.get("content") or ""
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content)
        return self.script.get(content, UNSCRIPTED)


def _chunks(said: str | Call) -> list[tuple[dict, str | None]]:
    """(delta, finish_reason) of each streamed chunk."""
    if isinstance(said, Call):
        function = {"name": said.name, "arguments": json.dumps(dict(said.arguments))}
        call = {"index": 0, "id": "call_1", "type": "function", "function": function}
        return [({"role": "assistant", "tool_calls": [call]}, None), ({}, "tool_calls")]
    words = said.split(" ")
    pieces = [word if i == 0 else f" {word}" for i, word in enumerate(words)]
    return [({"role": "assistant", "content": p}, None) for p in pieces] + [({}, "stop")]


def _handler(stand_in: StandIn) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            self._serve(None)

        def do_POST(self) -> None:
            self._serve(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

        def _serve(self, body: dict | None) -> None:
            stand_in.requests.append((self.path, body))
            stand_in.askers.append(self.headers.get("X-Signal-Agent"))
            time.sleep(stand_in.delays.get(self.path, 0))
            if self.path in stand_in.replies:
                return self._send(*stand_in.replies[self.path])
            if self.path == "/v1/chat/completions" and body is not None:
                return self._stream(body)
            reply = stand_in.answer(self.path, body)
            status = 404 if reply is None else 200
            self._send(status, {"Content-Type": "application/json"}, json.dumps(reply).encode())

        def _send(self, status: int, headers: Mapping[str, str], body: bytes) -> None:
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _stream(self, body: dict) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            head = {
                "id": "chatcmpl-1",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": body.get("model"),
            }
            events = [
                head | {"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
                for delta, finish in _chunks(stand_in.turn(body))
            ]
            usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
            events.append(head | {"choices": [], "usage": usage})
            for event in events:
                self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")

    return Handler

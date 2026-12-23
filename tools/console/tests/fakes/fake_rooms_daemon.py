"""A stand-in rooms daemon: a real loopback HTTP server that writes daemon.json.

Like the real one it takes one POST per connection, checks the console token, and answers
a path it has nothing for with 400 `no route <path>`.
"""

import asyncio
import json
import os
import secrets
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any

Reply = dict[str, Any] | Callable[[dict[str, Any]], dict[str, Any]]


class FakeRoomsDaemon:
    """Set answers per path, then start(); `calls` holds every (path, body) it took."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.calls: list[tuple[str, dict[str, Any]]] = []
        # path -> (status, a JSON reply, a function making one, or the exact bytes)
        self._replies: dict[str, tuple[int, Reply | bytes]] = {}
        self._drops: dict[str, int] = {}
        self._holds: dict[str, asyncio.Event] = {}
        self._handlers: set[asyncio.Task[Any]] = set()
        self._server: asyncio.Server | None = None
        self.token = ""

    def answer(self, path: str, reply: Reply) -> None:
        """Answer `path` with 200 and `reply` (or what `reply(body)` returns)."""
        self._replies[path] = (200, reply)

    def refuse(self, path: str, words: str, code: str | None = None) -> None:
        """Answer `path` with 400 `{error: words}`, and `code` when given."""
        self._replies[path] = (400, {"error": words, **({"code": code} if code else {})})

    def fail(self, path: str, status: int, words: str = "internal error (see daemon.log)") -> None:
        """Answer `path` with a 500 or 403."""
        self._replies[path] = (status, {"error": words})

    def raw(self, path: str, body: bytes) -> None:
        """Answer `path` with 200 and exactly these bytes."""
        self._replies[path] = (200, body)

    def drop(self, path: str, times: int = 1) -> None:
        """Close without a reply `times` times, then answer again."""
        self._drops[path] = times

    def hold(self, path: str) -> asyncio.Event:
        """Don't reply to `path` until the returned event is set."""
        return self._holds.setdefault(path, asyncio.Event())

    def bodies(self, path: str) -> list[dict[str, Any]]:
        """The bodies sent to `path`, oldest first."""
        return [body for called, body in self.calls if called == path]

    async def start(self) -> None:
        """Listen on a free port with a new token, and write daemon.json."""
        self.token = secrets.token_urlsafe(32)
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        record = {
            "port": self._server.sockets[0].getsockname()[1],
            "token": "cli-token-unused",
            "console_token": self.token,
            "pid": os.getpid(),
        }
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "daemon.json").write_text(json.dumps(record), encoding="utf-8")

    async def stop(self) -> None:
        """Stop listening and remove daemon.json."""
        (self.folder / "daemon.json").unlink(missing_ok=True)
        if self._server is None:
            return
        self._server.close()
        for task in list(self._handlers):
            task.cancel()
        await asyncio.gather(*self._handlers, return_exceptions=True)
        await self._server.wait_closed()
        self._server = None

    async def restart(self) -> None:
        """Stop, then start on a new port with a new token."""
        await self.stop()
        await self.start()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        self._handlers.add(task)
        try:
            await self._exchange(reader, writer)
        finally:
            self._handlers.discard(task)
            writer.close()

    async def _exchange(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        lines = (await reader.readuntil(b"\r\n\r\n")).decode("ascii").split("\r\n")
        path = lines[0].split(" ")[1]
        headers = dict(line.split(": ", 1) for line in lines[1:] if line)
        body = json.loads(await reader.readexactly(int(headers["Content-Length"])))
        if headers.get("Authorization") != f"Bearer {self.token}":
            return
        self.calls.append((path, body))
        if self._drops.get(path, 0) > 0:
            self._drops[path] -= 1
            return
        if path in self._holds:
            await self._holds[path].wait()
        status, reply = self._replies.get(path, (400, {"error": f"no route {path}"}))
        if callable(reply):
            reply = reply(body)
        payload = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
        head = (
            f"HTTP/1.1 {status} {HTTPStatus(status).phrase}\r\n"
            "Content-Type: application/json\r\n"
            f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n"
        )
        writer.write(head.encode("ascii") + payload)
        await writer.drain()

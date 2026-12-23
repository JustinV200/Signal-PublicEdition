"""A fake sessions daemon: real loopback TCP, the NDJSON + token wire format, canned replies.

Written to d03's contract: `send` and `stop_and_send` reply `{turn_id, queued}`;
`set_full_auto` echoes `on`, `approve` answers it was waiting, an op in `results` answers that,
every other op "pong".
`spawn` stands in for starting the daemon process: it only starts listening and
writes the token file, so a test sees "daemon down, then started" without any
real process.
"""

import asyncio
import json
import socket
from pathlib import Path
from typing import Any

TOKEN = "fake-daemon-token"


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class FakeDaemon:
    """Answers ping, ensure_main, the sends and the agent ops; records every request it accepts."""

    def __init__(self, state_dir: Path) -> None:
        self.state_dir = state_dir
        self.port = _free_port()  # picked up front: the client needs it to find the token file
        self.requests: list[tuple[str, dict[str, Any]]] = []
        self.spawns = 0
        # What `send` returns, or the error line it answers with when `send_error` is set.
        self.send_result: Any = {"turn_id": "t1", "queued": False}
        self.send_error: str | None = None
        # What `tree` returns (c05's Make one reads it).
        self.tree: Any = {"main": {"id": "main-id", "is_live": True}, "managers": []}
        # Ops that answer with an error line instead: {op: error words}.
        self.op_errors: dict[str, str] = {}
        # Ops that refuse these argument names ("doesn't take"), like an older daemon.
        self.refuse_args: dict[str, set[str]] = {}
        # What an op answers with: {op: result}.
        self.results: dict[str, Any] = {}
        self._server: asyncio.Server | None = None
        self._pending: asyncio.Task[None] | None = None

    def spawn(self, port: int) -> None:
        """Stand-in for starting the daemon process: begin listening shortly."""
        self.spawns += 1
        self._pending = asyncio.get_running_loop().create_task(self.start())

    async def start(self) -> None:
        """Listen on a free loopback port and write the token file the client reads."""
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", self.port)
        (self.state_dir / f"token-{self.port}").write_text(TOKEN, encoding="utf-8")

    async def stop(self) -> None:
        if self._pending is not None:
            await self._pending
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        request = json.loads(await reader.readline())
        if request.get("token") != TOKEN:
            reply: dict[str, Any] = {"ok": False, "error": "missing or wrong token"}
        else:
            reply = self._answer(request["op"], request["args"])
        writer.write(json.dumps(reply).encode() + b"\n")
        if reply["ok"] and request["op"] == "subscribe":
            # One event, then the daemon drops the subscriber for reading too slowly.
            for line in ({"type": "note", "text": "hi"}, {"ok": False, "error": "too slow"}):
                writer.write(json.dumps(line).encode() + b"\n")
        await writer.drain()
        writer.close()

    def _answer(self, op: str, args: dict[str, Any]) -> dict[str, Any]:
        if op != "ping":
            self.requests.append((op, args))
        if op == "ensure_main":
            return {"ok": True, "result": {"id": "main-id", "name": "main"}}
        refused = self.refuse_args.get(op, set()) & set(args)
        if refused:
            return {"ok": False, "error": f"{op} doesn't take {', '.join(sorted(refused))}"}
        if op in self.op_errors:
            return {"ok": False, "error": self.op_errors[op]}
        if op in self.results:
            return {"ok": True, "result": self.results[op]}
        if op in ("send", "stop_and_send") and self.send_error is not None:
            return {"ok": False, "error": self.send_error}
        if op in ("send", "stop_and_send"):
            return {"ok": True, "result": self.send_result}
        if op == "tree":
            return {"ok": True, "result": self.tree}
        if op == "set_full_auto":
            return {"ok": True, "result": {"full_auto": args.get("on", False)}}
        if op in ("approve", "answer_question"):
            return {"ok": True, "result": {"id": args["id"], "answered": True}}
        return {"ok": True, "result": "pong"}

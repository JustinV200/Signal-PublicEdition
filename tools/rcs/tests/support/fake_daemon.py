"""A fake sessions daemon on loopback, for MainLink and the daemon loop's owner tests.

It speaks the real wire format (one JSON request line, one reply line, token
checked) and records every accepted request. Main's id is always MAIN_ID.
"""

import json
import socketserver
import threading
from pathlib import Path

from rcs_tool.main_link import DaemonClient, MainLink

MAIN_ID = "main-1"
TOKEN = "fake-token"
# What each op the link uses answers with.
RESULTS = {
    "ensure_main": {"id": MAIN_ID, "state": "idle"},
    "tree": {"main": {"id": MAIN_ID, "state": "stopped"}, "managers": []},
    "send": {"id": MAIN_ID, "turn_id": "turn-1", "queued": False},
    "interrupt": {"id": MAIN_ID},
    "clear": {"id": MAIN_ID},
}


class FakeDaemon:
    """Serves on 127.0.0.1 with a token file in `state_dir`; use as a context manager.

    Attributes:
        requests: Each accepted (op, args), in order.
    """

    def __init__(self, state_dir: Path) -> None:
        self.requests: list[tuple[str, dict]] = []
        fake = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                request = json.loads(self.rfile.readline())
                if request.get("token") != TOKEN:
                    reply = {"ok": False, "error": "bad token"}
                else:
                    fake.requests.append((request["op"], request["args"]))
                    reply = {"ok": True, "result": RESULTS[request["op"]]}
                self.wfile.write((json.dumps(reply) + "\n").encode("utf-8"))

        self._server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / f"token-{self.port}").write_text(TOKEN, encoding="utf-8")
        self.client = DaemonClient(state_dir, self.port)

    def __enter__(self) -> "FakeDaemon":
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self._server.shutdown()
        self._server.server_close()

    def ops(self) -> list[str]:
        """The op names received, in order."""
        return [op for op, _ in self.requests]

    def prompts(self) -> list[str]:
        """The prompts main was sent."""
        return [args["prompt"] for op, args in self.requests if op == "send"]


def link_to(daemon: FakeDaemon, mint_job=lambda: "Zx9_job-id-12345") -> MainLink:
    """A MainLink aimed at `daemon`."""
    return MainLink(daemon.client, mint_job)

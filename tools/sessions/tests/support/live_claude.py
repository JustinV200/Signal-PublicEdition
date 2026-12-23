"""Fakes for adopting a live Claude Code session: registry entries, an inbox, appended replies.

The registry entries name a real live process (the test's own, by default)
with its start time encoded the way Claude Code writes procStart, so the
liveness check runs for real. The fake inbox is a throwaway named pipe on
Windows and a Unix socket elsewhere, so no test writes to a real session.
"""

import asyncio
import json
import os
import shutil
import sys
import tempfile
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psutil

PEER_TOKEN = "test-peer-token"
FILETIME_EPOCH_OFFSET_S = 11_644_473_600
FILETIME_TICKS_PER_S = 10_000_000
# The shape Claude Code uses (\\.\pipe\LOCAL\cc-msg-<hex>), so tests cover multi-segment names.
FAKE_PIPE_PREFIX = r"\\.\pipe\LOCAL\claude-sessions-test-"
# A well-formed inbox address nothing listens on, for entries no test sends to.
UNUSED_INBOX = f"{FAKE_PIPE_PREFIX}unused" if sys.platform == "win32" else "/nonexistent/inbox.sock"


def proc_start_of(pid: int, shift_s: float = 0.0) -> int:
    """The procStart Claude Code would record for pid (FILETIME on Windows, boot ticks on Linux).

    Encoded here independently of daemon.adopt.liveness, so the test checks its decoding.

    Args:
        pid: A live process.
        shift_s: Seconds to move the start time by (a reused pid's entry).
    """
    created = psutil.Process(pid).create_time() + shift_s
    if sys.platform == "win32":
        return round((created + FILETIME_EPOCH_OFFSET_S) * FILETIME_TICKS_PER_S)
    return round((created - psutil.boot_time()) * os.sysconf("SC_CLK_TCK"))


@dataclass
class LiveEntry:
    """One fake registry entry; write() (re)writes its files."""

    sessions_dir: Path
    cwd: Path
    socket_path: str
    pid: int = field(default_factory=os.getpid)
    proc_start: int | None = None
    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    status: str = "idle"
    name: str = "Fake live session"

    def write(self) -> "LiveEntry":
        """Write `<pid>.json` and its `<pid>.<hash>.key`, as Claude Code does."""
        proc_start = str(
            self.proc_start if self.proc_start is not None else proc_start_of(self.pid)
        )
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        entry = {
            "pid": self.pid,
            "sessionId": self.session_id,
            "cwd": str(self.cwd),
            "procStart": proc_start,
            "peerProtocol": 1,
            "entrypoint": "claude-vscode",
            "messagingSocketPath": self.socket_path,
            "name": self.name,
            "status": self.status,
        }
        key = {"peerToken": PEER_TOKEN, "procStartFt": proc_start}
        (self.sessions_dir / f"{self.pid}.json").write_text(json.dumps(entry), encoding="utf-8")
        key_file = self.sessions_dir / f"{self.pid}.{uuid.uuid4().hex}.key"
        key_file.write_text(json.dumps(key), encoding="utf-8")
        return self


def append_reply(transcript: Path, text: str, message_id: str) -> None:
    """Append one finished assistant text block, as the live session writes it."""
    entry = {
        "type": "assistant",
        "isSidechain": False,
        "message": {
            "id": message_id,
            "role": "assistant",
            "content": [{"type": "text", "text": text}],
        },
    }
    with transcript.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry) + "\n")


@dataclass
class FakeInbox:
    """A running fake inbox; frames() parses what senders wrote."""

    address: str
    received: bytearray = field(default_factory=bytearray)

    def frames(self) -> list[dict[str, Any]]:
        return [json.loads(line) for line in self.received.decode("utf-8").splitlines()]


class _ReadingInbox(asyncio.Protocol):
    """Like Claude Code's inbox: reads, sends nothing back."""

    def __init__(self, received: bytearray) -> None:
        self._received = received

    def data_received(self, data: bytes) -> None:
        self._received.extend(data)


class _RefusingInbox(asyncio.Protocol):
    """Like Claude Code after a wrong token: closes at once."""

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        transport.close()


@asynccontextmanager
async def fake_inbox(*, is_refusing: bool = False) -> AsyncIterator[FakeInbox]:
    """Serve a fake inbox for the `async with` block (refusing every sender when asked)."""
    loop = asyncio.get_running_loop()
    socket_dir = None
    if sys.platform == "win32":
        inbox = FakeInbox(f"{FAKE_PIPE_PREFIX}{uuid.uuid4().hex}")
    else:
        socket_dir = tempfile.mkdtemp()
        inbox = FakeInbox(os.path.join(socket_dir, "inbox.sock"))

    def make_protocol() -> asyncio.Protocol:
        return _RefusingInbox() if is_refusing else _ReadingInbox(inbox.received)

    if sys.platform == "win32":
        servers = await loop.start_serving_pipe(make_protocol, inbox.address)  # type: ignore[attr-defined]
    else:
        servers = [await loop.create_unix_server(make_protocol, inbox.address)]
    try:
        yield inbox
    finally:
        for server in servers:
            server.close()
        if socket_dir is not None:
            shutil.rmtree(socket_dir, ignore_errors=True)

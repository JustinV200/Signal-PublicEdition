"""FullAutoLog: writes a brief entry for every tool call full auto allowed (spec 7.4 and 15).

The entry is written by running the brief tool's `brief log` command as its
own process, so the sessions tool stays standalone. Logging never delays the
call: log() queues the entry, and one process at a time writes them. A room's
calls are also written to a file first (RoomCallLog). A failed write
is logged as a warning (the call already ran). Tool input is Claude's text,
which may echo email or web pages, so entries are marked untrusted, and
characters the brief refuses are replaced first so no entry is turned away.
"""

import asyncio
import json
import logging
import os
import re
import time
import unicodedata
from collections import deque
from collections.abc import Awaitable, Callable
from pathlib import Path

from claude_sessions.approvals.approver import ApprovalRequest
from claude_sessions.config import REPO_ROOT

logger = logging.getLogger(__name__)

BRIEF_PROJECT = REPO_ROOT / "tools" / "brief"
BRIEF_COMMAND = ("uv", "run", "--project", str(BRIEF_PROJECT), "--frozen", "--no-sync", "brief")
BRIEF_KIND = "done"
BRIEF_PRIORITY = "low"
BRIEF_SOURCE = "sessions"
# signal_brief's limits for a title and a detail.
MAX_TITLE_CHARS = 140
MAX_DETAIL_CHARS = 600
COMMAND_TIMEOUT_S = 30.0
# Room calls waiting for an entry; past this they are only counted (room_calls.jsonl has them).
MAX_WAITING = 200
# The longest a shutdown waits for the entries still to be written.
DRAIN_TIMEOUT_S = 30.0
ROOM_CALLS_FILE_NAME = "room_calls.jsonl"
MAX_ROOM_CALLS_BYTES = 5 * 1024 * 1024
# shortcut: copied from packages/brief signal_brief/text.py (FORBIDDEN_CATEGORIES,
# INVISIBLE), since this tool stays standalone; update both together if the brief's rule
# changes. Never allowed: Cc control, Cf format, Cs surrogate, Co private use, Cn
# unassigned, Zl and Zp separators, and letters and marks that render as nothing.
FORBIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"})
INVISIBLE = re.compile(
    "[\ufe00-\ufe0f\U000e0100-\U000e01ef\u180b-\u180d\u180f"
    "\u034f\u17b4\u17b5\u115f\u1160\u3164\uffa0\U00016fe4]"
)

# Runs one argv to completion; raises on failure. Tests pass a fake brief runner.
RunBrief = Callable[[list[str]], Awaitable[None]]


async def run_brief_command(argv: list[str]) -> None:
    """Run argv with Python in UTF-8 mode (titles may hold any character).

    Raises:
        RuntimeError: The command exited non-zero.
        TimeoutError: It took longer than COMMAND_TIMEOUT_S (it is killed).
        OSError: It couldn't be started (no uv on PATH).
    """
    process = await asyncio.create_subprocess_exec(
        *argv,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    try:
        async with asyncio.timeout(COMMAND_TIMEOUT_S):
            _, stderr = await process.communicate()
    except (TimeoutError, asyncio.CancelledError):
        process.kill()
        raise
    if process.returncode != 0:
        message = stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"brief log exited {process.returncode}: {message}")


def brief_log_argv(request: ApprovalRequest) -> list[str]:
    """The `brief log` command line for one allowed call.

    Args:
        request: The call full auto allowed.

    Returns:
        argv: a low-priority, untrusted "done" entry naming the repo and tool,
        with the call's description as the detail.
    """
    title = clean_brief_text(
        f"Full auto ran {request.tool_name} in {request.repo_name}", MAX_TITLE_CHARS
    )
    detail = clean_brief_text(
        f"{request.session_id}: {request.description}", MAX_DETAIL_CHARS, True
    )
    return [
        *BRIEF_COMMAND, "log", BRIEF_KIND, title, "--detail", detail,
        "--priority", BRIEF_PRIORITY, "--source", BRIEF_SOURCE, "--untrusted",
    ]  # fmt: skip


class FullAutoLog:
    """Writes one brief entry per allowed call, one at a time, without making the call wait.

    The owner's own sessions' calls have no queue limit and go first: a room's run, which other
    members steer, mustn't push them out. A shutdown still drops what `drain` can't write in time.
    """

    def __init__(self, run_brief: RunBrief = run_brief_command) -> None:
        """Configure the log.

        Args:
            run_brief: Runs the `brief log` argv; tests pass a fake brief runner.
        """
        self._run_brief = run_brief
        self._own: deque[ApprovalRequest] = deque()
        self._rooms: deque[ApprovalRequest] = deque()
        self._missed = 0  # Room calls that found their queue full.
        self._missed_in_flight = 0  # Those in the "more calls" entry being written.
        self._in_flight: ApprovalRequest | None = None  # Taken off its queue, being written.
        self._writer: asyncio.Task[None] | None = None

    def log(self, request: ApprovalRequest) -> None:
        """Queue the entry for request; returns at once. A room's call past MAX_WAITING is
        only counted."""
        if not request.is_room:
            self._own.append(request)
        elif len(self._rooms) < MAX_WAITING:
            self._rooms.append(request)
        else:
            self._missed += 1
        if self._writer is None or self._writer.done():
            self._writer = asyncio.create_task(self._write_all())

    async def drain(self, timeout_s: float = DRAIN_TIMEOUT_S) -> None:
        """Wait for the entries still being written (at shutdown, and in tests), at most
        timeout_s; what is left then is dropped with a warning."""
        if self._writer is None:
            return
        await asyncio.wait({self._writer}, timeout=timeout_s)
        if not self._writer.done():
            waiting = [*self._own, *self._rooms, *filter(None, [self._in_flight])]
            logger.warning(
                "%d full-auto calls weren't written to the brief in time, %d of them the owner's",
                len(waiting) + self._missed + self._missed_in_flight,
                sum(not request.is_room for request in waiting),
            )
            self._writer.cancel()
            await asyncio.gather(self._writer, return_exceptions=True)

    async def _write_all(self) -> None:
        """Write until nothing waits; a failure is logged, since the call already ran."""
        while self._own or self._rooms or self._missed:
            if self._own or self._rooms:
                self._in_flight = (self._own or self._rooms).popleft()
                argv = brief_log_argv(self._in_flight)
            else:
                self._missed_in_flight, self._missed = self._missed, 0
                argv = _missed_argv(self._missed_in_flight)
            try:
                await self._run_brief(argv)
            except Exception:
                logger.exception("Couldn't log full-auto calls to the brief")
            self._in_flight, self._missed_in_flight = None, 0


class RoomCallLog:
    """Every call a room's full auto allows, on disk before it runs, then to the brief."""

    def __init__(self, state_dir: Path, brief: FullAutoLog) -> None:
        """Write `<state_dir>/room_calls.jsonl` and queue the brief entries on brief."""
        self._path = state_dir / ROOM_CALLS_FILE_NAME
        self._brief = brief

    def record(self, request: ApprovalRequest) -> None:
        """Append one line (the file is rotated at MAX_ROOM_CALLS_BYTES), then queue the entry.

        Raises:
            OSError: The line couldn't be written, so the call mustn't run.
        """
        line = {
            "at": time.time(),
            "run": request.session_id,
            "agent": request.repo_name,
            "tool": request.tool_name,
            "call": request.description,
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if self._path.exists() and self._path.stat().st_size >= MAX_ROOM_CALLS_BYTES:
            os.replace(self._path, self._path.with_name(f"{ROOM_CALLS_FILE_NAME}.1"))
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(line) + "\n")
        self._brief.log(request)


def _missed_argv(count: int) -> list[str]:
    """The `brief log` command line saying how many calls got no entry of their own."""
    title = f"Full auto ran {count} more calls than the brief lists"
    return [
        *BRIEF_COMMAND, "log", BRIEF_KIND, title,
        "--priority", BRIEF_PRIORITY, "--source", BRIEF_SOURCE,
    ]  # fmt: skip


def clean_brief_text(text: str, max_chars: int, keep_newlines: bool = False) -> str:
    """text without the characters the brief refuses (each becomes a space), cut to max_chars.

    A refused entry would leave a full-auto call unlogged, so this applies
    signal_brief.text's own rule before the brief sees the text.
    """
    kept = (
        char if (keep_newlines and char == "\n") or not _is_forbidden(char) else " "
        for char in text
    )
    return "".join(kept).strip()[:max_chars]


def _is_forbidden(char: str) -> bool:
    """signal_brief.text's character rule: a forbidden category or an invisible letter."""
    return unicodedata.category(char) in FORBIDDEN_CATEGORIES or bool(INVISIBLE.match(char))

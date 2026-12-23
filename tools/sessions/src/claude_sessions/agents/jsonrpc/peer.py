"""JsonRpcPeer: a child process spoken to in JSON-RPC, one JSON object per line.

The generic half of an agent adapter (ACP now, Codex's app-server later). It reads lines
in order and handles each before the next one, so a caller sees messages the way the
process wrote them. It never kills anything: agent_process.close_process does.
"""

import asyncio
import contextlib
import json
import logging
import subprocess
from collections import deque
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

MAX_LINE_BYTES = 8 * 1024 * 1024
STDERR_LINES_KEPT = 20
STDERR_LINE_CHARS = 500
EXIT_WAIT_S = 5.0
# After the process exits, how long its last lines get to arrive (a child of it may hold
# the pipe open, so the end of the stream can't be waited for).
_DRAIN_WAIT_S = 1.0
_POLL_S = 0.05
METHOD_NOT_FOUND = -32601
INTERNAL_ERROR = -32603

# (method, params, request id) -> the awaitable result. Called in reading order.
OnRequest = Callable[[str, Mapping, int | str], Awaitable[Any]]
OnNotification = Callable[[str, Mapping], None]


class PeerClosed(Exception):
    """The process is gone or said something unreadable; nothing more can be exchanged."""


class JsonRpcError(Exception):
    """An error reply, from the process or (raised by a request handler) to it."""

    def __init__(self, message: str, code: int = INTERNAL_ERROR, data: object = None) -> None:
        super().__init__(message)
        self.code = code
        self.data = data


class JsonRpcPeer:
    """One child process and the calls in both directions."""

    def __init__(
        self,
        argv: tuple[str, ...],
        cwd: Path,
        env: Mapping[str, str],
        on_request: OnRequest,
        on_notification: OnNotification,
        *,
        is_private: bool = False,
    ) -> None:
        """Hold what to run; nothing runs until start().

        Args:
            argv: The command.
            cwd: Its folder.
            env: Its whole environment.
            on_request: Answers the process's requests; a raise sends an error reply.
            on_notification: Takes its notifications.
            is_private: A private agent's: what the process says never reaches the log.
        """
        self._is_private = is_private
        self._argv, self._cwd, self._env = argv, cwd, dict(env)
        self._on_request, self._on_notification = on_request, on_notification
        self._process: asyncio.subprocess.Process | None = None
        self._calls: dict[int, asyncio.Future] = {}
        self._tasks: list[asyncio.Task] = []
        self._answering: set[asyncio.Task] = set()
        self._stderr: deque[str] = deque(maxlen=STDERR_LINES_KEPT)
        self._last_id = 0
        self._closed: PeerClosed | None = None
        self._is_closed = asyncio.Event()

    async def start(self) -> None:
        """Start the process and read from it.

        Raises:
            OSError: It couldn't be started.
        """
        self._process = await asyncio.create_subprocess_exec(
            *self._argv,
            cwd=self._cwd,
            env=self._env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            limit=MAX_LINE_BYTES,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        reader = asyncio.create_task(self._read())
        errors = asyncio.create_task(self._read_stderr())
        self._tasks = [reader, errors, asyncio.create_task(self._watch(reader, errors))]

    async def call(self, method: str, params: Mapping, timeout_s: float | None = None) -> Any:
        """Send a request and wait for its result.

        The caller runs on from the reply before the next line is read.

        Raises:
            PeerClosed: The process is gone.
            JsonRpcError: It replied with an error.
            TimeoutError: No reply within timeout_s.
        """
        self._last_id += 1
        call_id = self._last_id
        reply = asyncio.get_running_loop().create_future()
        self._write({"id": call_id, "method": method, "params": params})
        self._calls[call_id] = reply
        try:
            async with asyncio.timeout(timeout_s):
                return await reply
        finally:
            self._calls.pop(call_id, None)

    async def notify(self, method: str, params: Mapping) -> None:
        """Send a notification.

        Raises:
            PeerClosed: The process is gone.
        """
        self._write({"method": method, "params": params})

    @property
    def is_closed(self) -> bool:
        """True once nothing more can be exchanged."""
        return self._closed is not None

    async def wait_closed(self) -> PeerClosed:
        """Wait until nothing more can be exchanged; returns why."""
        await self._is_closed.wait()
        return self._closed

    async def close(self) -> None:
        """Close its stdin and wait EXIT_WAIT_S for it to exit; kills nothing. Repeatable."""
        process = self._process
        if process is not None:
            process.stdin.close()
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(EXIT_WAIT_S):
                    while process.returncode is None:
                        await asyncio.sleep(_POLL_S)
        self._fail("The agent was closed.")
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    def _write(self, message: Mapping) -> None:
        if self._closed is not None or self._process is None:
            raise self._closed or PeerClosed("The agent isn't running.")
        line = json.dumps({"jsonrpc": "2.0", **message}) + "\n"
        self._process.stdin.write(line.encode())

    async def _read(self) -> None:
        """Handle each line until the stream ends or a line can't be read."""
        try:
            while line := await self._process.stdout.readline():
                if not line.strip():
                    continue
                message = json.loads(line)
                if not isinstance(message, dict):
                    raise ValueError("a line isn't an object")
                if await self._handle(message):
                    await asyncio.sleep(0)  # Let the caller of that reply run first.
        except (ValueError, RecursionError, OSError) as error:
            self._fail(f"The agent sent something unreadable: {error}")

    async def _handle(self, message: dict) -> bool:
        """Route one message; True when it answered a call of ours."""
        method, message_id = message.get("method"), message.get("id")
        params = message.get("params")
        params = params if isinstance(params, dict) else {}
        if isinstance(method, str):
            if type(message_id) in (int, str):
                self._answer(method, params, message_id)
            elif message_id is None:
                try:
                    self._on_notification(method, params)
                except Exception:
                    detail = not self._is_private
                    logger.error("Handling %s from the agent failed", method, exc_info=detail)
            return False
        reply = self._calls.get(message_id) if type(message_id) is int else None
        if reply is None or reply.done():
            return False
        error = message.get("error")
        if error is None and "result" in message:
            reply.set_result(message["result"])
        else:
            text = error.get("message") if isinstance(error, dict) else None
            data = error.get("data") if isinstance(error, dict) else None
            text = str(text or "The agent sent a broken reply.")
            reply.set_exception(JsonRpcError(text, data=data))
        return True

    def _answer(self, method: str, params: dict, request_id: int | str) -> None:
        """Start the reply to one request; the handler is entered now, in reading order."""
        try:
            pending = self._on_request(method, params, request_id)
        except Exception as error:
            self._send_error(request_id, error)
            return
        task = asyncio.create_task(self._reply(request_id, pending))
        self._answering.add(task)
        task.add_done_callback(self._answering.discard)

    async def _reply(self, request_id: int | str, pending: Awaitable[Any]) -> None:
        try:
            result = await pending
            with contextlib.suppress(PeerClosed):
                self._write({"id": request_id, "result": result})
        except Exception as error:
            self._send_error(request_id, error)

    def _send_error(self, request_id: int | str, error: Exception) -> None:
        code = error.code if isinstance(error, JsonRpcError) else INTERNAL_ERROR
        said = "(private)" if self._is_private else error
        logger.warning("Refused a request from the agent: %s", said)
        with contextlib.suppress(PeerClosed):
            self._write({"id": request_id, "error": {"code": code, "message": str(error)}})

    async def _read_stderr(self) -> None:
        """Log stderr and keep its last lines for the reason an exit is reported with."""
        while True:
            try:
                line = await self._process.stderr.readline()
            except ValueError:
                continue  # One line over the limit; asyncio dropped it.
            if not line:
                return
            text = line.decode(errors="replace").rstrip()[:STDERR_LINE_CHARS]
            self._stderr.append(text)
            if not self._is_private:
                logger.info("agent: %s", text)

    async def _watch(self, reader: asyncio.Task, errors: asyncio.Task) -> None:
        """Close once the process has exited or the reader is done."""
        while self._process.returncode is None and not reader.done():
            await asyncio.sleep(_POLL_S)
        await asyncio.wait({reader, errors}, timeout=_DRAIN_WAIT_S)
        self._fail("The agent exited.")

    def _fail(self, reason: str) -> None:
        """Close once: fail every waiting call and stop answering."""
        if self._closed is not None:
            return
        tail = "\n".join(self._stderr)
        self._closed = PeerClosed(f"{reason}\n{tail}" if tail else reason)
        for reply in self._calls.values():
            if not reply.done():
                reply.set_exception(PeerClosed(str(self._closed)))
        for task in self._answering:
            task.cancel()
        self._is_closed.set()

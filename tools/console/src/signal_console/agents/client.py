"""The console's own client for the sessions daemon: NDJSON over loopback TCP, with a token.

Standalone on purpose (tools stay standalone): it speaks the daemon's wire format
(one JSON request line, one reply line; see tools/sessions' ipc/README.md) without
importing that tool. `call` sends one request on a fresh connection and starts the
daemon first when nothing answers; `subscribe` holds a connection open and yields
the daemon's event lines.
"""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

from signal_console.agents.spawn import DEFAULT_DAEMON_PORT, SESSIONS_STATE_DIR, spawn_daemon
from signal_console.paths import LOOPBACK_HOST

log = logging.getLogger(__name__)
# The daemon names its token file `token` on the default port, `token-<port>` elsewhere.
TOKEN_FILE_NAME = "token"
MAX_LINE_BYTES = 1024 * 1024
CONNECT_TIMEOUT_S = 3.0
REPLY_TIMEOUT_S = 30.0
STARTUP_TIMEOUT_S = 20.0
POLL_INTERVAL_S = 0.25
# The daemon words an unexpected failure "internal error in the sessions daemon: <exception>".
INTERNAL_ERROR_PREFIX = "internal error"
DAEMON_TROUBLE = "The sessions daemon hit an unexpected error (the details are in its log)."


class DaemonError(RuntimeError):
    """The daemon can't be reached or refused the request; the message says why."""

    def public_text(self) -> str:
        """The message safe for the page and the phone feed.

        An internal error's exception text can name local paths or internals, so it
        becomes DAEMON_TROUBLE; the daemon has already logged the details.
        """
        text = str(self)
        return DAEMON_TROUBLE if text.startswith(INTERNAL_ERROR_PREFIX) else text


class DaemonRefused(DaemonError):  # noqa: N818 (names a reply, not a failure)
    """The daemon understood the request and refused it, with words safe to show (not internal)."""


class DaemonNotRunning(DaemonError):  # noqa: N818 (names a state, not a failure)
    """Nothing answers on the daemon's port (or it has no token file yet)."""


class DaemonClient:
    """Talks to the sessions daemon, starting it when it is down."""

    def __init__(
        self,
        state_dir: Path = SESSIONS_STATE_DIR,
        port: int = DEFAULT_DAEMON_PORT,
        spawn: Callable[[int], None] = spawn_daemon,
    ) -> None:
        """Set where the daemon lives.

        Args:
            state_dir: The sessions tool's state folder (holds the token file).
            port: The daemon's loopback port.
            spawn: Starts the daemon process; tests pass a fake.
        """
        self._state_dir = state_dir
        self._port = port
        self._spawn = spawn
        # One start at a time: concurrent sends while it is down share one daemon.
        self._start_lock = asyncio.Lock()

    async def call(
        self, op: str, args: dict[str, Any] | None = None, *, start_if_down: bool = True
    ) -> Any:
        """Send one request and return the daemon's result, starting the daemon if it is down.

        Args:
            op: The daemon op, e.g. "ensure_main".
            args: Its arguments.
            start_if_down: False to let DaemonNotRunning through instead of starting the
                daemon (for a message that isn't worth waking it for).

        Raises:
            DaemonNotRunning: Down, and `start_if_down` is False.
            DaemonError: The daemon couldn't be started, didn't reply, or refused the request.
        """
        try:
            return await self._call_once(op, args)
        except DaemonNotRunning:
            if not start_if_down:
                raise
            await self._start()
        return await self._call_once(op, args)

    async def commands(self, agent: str) -> dict[str, Any]:
        """The agent's commands: `{agent, commands: [{name, description, kind, ...}]}`."""
        return await self.call("commands", {"agent": agent})

    async def set_model(self, agent: str, model: str) -> Any:
        """Switch the agent's model (an alias like "sonnet" or a full id); returns its status."""
        return await self.call("set_model", {"agent": agent, "model": model})

    async def answer_question(
        self, question_id: str, answers: dict[str, str] | None = None, *, skipped: bool = False
    ) -> dict[str, Any]:
        """Answer or skip a waiting question; `{id, answered}` (answered is false once it ended)."""
        args: dict[str, Any] = {"id": question_id}
        if skipped:
            args["skipped"] = True
        else:
            args["answers"] = answers
        return await self.call("answer_question", args)

    async def subscribe(self, client: str) -> AsyncIterator[dict[str, Any]]:
        """Yield the daemon's event lines until it closes the stream (starts it if it is down).

        Args:
            client: Who is subscribing, e.g. "console".

        Raises:
            DaemonError: As for `call`, or the daemon dropped this subscriber.
        """
        try:
            reader, writer = await self._open("subscribe", {"client": client})
        except DaemonNotRunning:
            await self._start()
            reader, writer = await self._open("subscribe", {"client": client})
        try:
            while line := await self._read_event_line(reader):
                try:
                    event = json.loads(line)
                except ValueError as error:
                    raise DaemonError("the sessions daemon sent a bad event line") from error
                if event.get("ok") is False:  # an error line ends the stream
                    raise DaemonError(str(event.get("error")))
                yield event
        finally:
            writer.close()

    async def _read_event_line(self, reader: asyncio.StreamReader) -> bytes:
        """The next event line (b"" once the daemon ends the stream); too long is a DaemonError."""
        try:
            return await reader.readline()
        except ValueError as error:  # readline's limit overrun
            raise DaemonError("the sessions daemon sent an over-long event line") from error

    async def _call_once(self, op: str, args: dict[str, Any] | None) -> Any:
        reader, writer = await self._open(op, args)
        try:
            return await self._reply(reader)
        finally:
            writer.close()

    async def _open(
        self, op: str, args: dict[str, Any] | None
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Connect and send the request line; for `subscribe` the ack is read here."""
        name = TOKEN_FILE_NAME
        if self._port != DEFAULT_DAEMON_PORT:
            name = f"{TOKEN_FILE_NAME}-{self._port}"
        try:
            token = (self._state_dir / name).read_text(encoding="utf-8").strip()
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(LOOPBACK_HOST, self._port, limit=MAX_LINE_BYTES + 1),
                CONNECT_TIMEOUT_S,
            )
        except (OSError, TimeoutError) as error:
            raise DaemonNotRunning("the sessions daemon isn't running") from error
        line = json.dumps({"op": op, "args": args or {}, "token": token}) + "\n"
        writer.write(line.encode("utf-8"))
        await writer.drain()
        if op == "subscribe":
            await self._reply(reader)
        return reader, writer

    async def _reply(self, reader: asyncio.StreamReader) -> Any:
        """One reply line's result, or DaemonError."""
        try:
            line = await asyncio.wait_for(reader.readline(), REPLY_TIMEOUT_S)
            reply = json.loads(line)
        except (TimeoutError, ValueError) as error:
            raise DaemonError("the sessions daemon sent no usable reply") from error
        if reply.get("ok") is not True:
            text = str(reply.get("error") or "the sessions daemon refused the request")
            is_internal = text.startswith(INTERNAL_ERROR_PREFIX)
            raise (DaemonError if is_internal else DaemonRefused)(text)
        return reply.get("result")

    async def _start(self) -> None:
        """Start the daemon and wait for it to answer ping (a no-op if another caller did)."""
        # The wait stays inside the lock, so a second caller sees the daemon up, not "down".
        async with self._start_lock:
            if await self._is_up():
                return
            try:
                self._spawn(self._port)
            except OSError as error:
                # The OS text can name local paths and this reaches the shared feed: log it only.
                log.warning("couldn't start the sessions daemon: %s", error)
                raise DaemonError("the sessions daemon couldn't be started") from error
            deadline = time.monotonic() + STARTUP_TIMEOUT_S
            while time.monotonic() < deadline:
                await asyncio.sleep(POLL_INTERVAL_S)
                if await self._is_up():
                    return
        raise DaemonError(f"the sessions daemon didn't start within {STARTUP_TIMEOUT_S:.0f} s")

    async def _is_up(self) -> bool:
        """True when the daemon answers ping."""
        try:
            await self._call_once("ping", None)
        except DaemonNotRunning:
            return False
        return True

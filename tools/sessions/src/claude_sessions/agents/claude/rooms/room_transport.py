"""RoomTransport: the SDK's CLI transport, with a hold on everything a room session starts.

Closing the CLI isn't enough: a script its shell tool started runs on. On Windows each room
session's CLI goes in a job object of its own (kill on close, no breakaway), so whatever it
starts is in the job too. Elsewhere the processes are found by the SIGNAL_ROOM_RUN marker
the CLI's environment carries (claude_sessions.processes). RoomClient (client.py) kills
through here before it disconnects, and confirms afterwards that nothing is left.
"""

import asyncio
import contextlib
import os
from collections.abc import AsyncIterator

from claude_agent_sdk import ClaudeAgentOptions
from claude_agent_sdk._internal.permissions import configure_can_use_tool
from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport

from claude_sessions.processes import (
    KILL_ON_JOB_CLOSE,
    RUN_MARKER_ENV,
    JobObject,
    kill_marked,
    marked_processes,
)

# How long confirm_dead waits for killed processes to be gone.
CONFIRM_WAIT_S = 5.0
_POLL_S = 0.05
CLOSED_WORDS = "the room session was closed while it started"


async def _no_prompt() -> AsyncIterator[dict]:
    """The empty prompt stream ClaudeSDKClient gives its transport."""
    return
    yield {}


class RoomTransport(SubprocessCLITransport):
    """One room session's CLI and the processes under it."""

    def __init__(self, options: ClaudeAgentOptions) -> None:
        """Build the transport; the SDK applies no options to a custom one, so it gets them all."""
        # shortcut: SDK 0.2.201 has no public way to subclass its transport.
        super().__init__(prompt=_no_prompt(), options=configure_can_use_tool(options))
        self._run = options.env.get(RUN_MARKER_ENV)
        self._job: JobObject | None = None
        self._is_killed = False

    async def connect(self) -> None:
        """Start the CLI and take hold of it before anything is sent to it.

        Raises:
            OSError: The job couldn't be made, so nothing is started.
            RuntimeError: The session was closed meanwhile.
        """
        if self._is_killed:
            raise RuntimeError(CLOSED_WORDS)
        if os.name == "nt" and self._job is None:
            self._job = JobObject(KILL_ON_JOB_CLOSE)
        await super().connect()
        if self._job is not None:
            # The CLI starts nothing before it gets input, so nothing escapes before this.
            try:
                self._job.assign(self._process.pid)
            except OSError:
                self._process.kill()
                raise
        if self._is_killed:
            # A close overtook the spawn and may have let the job go: kill the CLI itself.
            # One that already exited counts as killed (asyncio raises for it on Linux).
            with contextlib.suppress(ProcessLookupError):
                self._process.kill()
            await self.kill()
            raise RuntimeError(CLOSED_WORDS)

    async def kill(self) -> None:
        """Kill the CLI and everything it started, and let nothing start afterwards."""
        self._is_killed = True
        if self._job is not None:
            self._job.terminate()
        elif os.name != "nt" and self._run:
            await asyncio.to_thread(kill_marked, {self._run})

    async def confirm_dead(self) -> None:
        """Wait until nothing is left, then let go of the job.

        Raises:
            RuntimeError: Something is still alive after CONFIRM_WAIT_S.
        """
        loop = asyncio.get_running_loop()
        deadline = loop.time() + CONFIRM_WAIT_S
        while await self._left():
            if loop.time() > deadline:
                raise RuntimeError("processes of the room session are still alive")
            await asyncio.sleep(_POLL_S)
        if self._job is not None:
            self._job.close()
            self._job = None

    async def _left(self) -> int:
        """How many of the session's processes are alive."""
        if self._job is not None:
            return self._job.active_processes()
        if os.name != "nt" and self._run:
            return len(await asyncio.to_thread(marked_processes, {self._run}))
        return 0

"""What a session watches for in updates to stop a turn or a command.

A command that went to the background is stopped at once, by its marked pid. A model server
that didn't answer three times in one prompt ends the turn.
"""

import asyncio
import logging
from collections.abc import Callable, Mapping

from claude_sessions.agents.acp.profile import AcpProfile
from claude_sessions.agents.acp.turn import Turn
from claude_sessions.processes import stop_command

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
MODEL_GONE = "The local model stopped answering."
WONT_STOP = "A command wouldn't stop. Close this agent."


class Watch:
    """One session's watch over retries and overrunning commands."""

    def __init__(self, profile: AcpProfile, agent_id: str, give_up: Callable[[Turn], None]) -> None:
        """Watch updates of one agent; give_up tells the agent to stop the turn's prompt."""
        self._profile = profile
        self._agent_id = agent_id
        self._give_up = give_up
        self._retries = 0
        self._commands: dict[tuple[str, int], None] = {}  # Seen (call id, pid), in order.
        self._stopping: set[asyncio.Task] = set()

    def new_prompt(self) -> None:
        """A prompt goes out: retries count from zero."""
        self._retries = 0

    def see(self, update: Mapping, turn: Turn | None) -> None:
        """Act on one update of the session; turn is the one whose prompt is out, if any."""
        pid = self._profile.overrun_pid(update)
        if pid is not None:
            self._overrun((str(update.get("toolCallId")), pid), turn)
        if turn is not None and self._profile.is_retry(update):
            self._retries += 1
            if self._retries == MAX_RETRIES:
                turn.fail(MODEL_GONE)
                self._give_up(turn)

    def stop_commands(self) -> None:
        """Stop every command seen so far (a clear leaves the old conversation able to work)."""
        for _, pid in self._commands:
            self._stop(pid, None)

    async def settle(self) -> None:
        """Wait until the stops asked for are done."""
        while self._stopping:
            await asyncio.wait(set(self._stopping))

    def _overrun(self, command: tuple[str, int], turn: Turn | None) -> None:
        if command in self._commands:
            return
        self._commands[command] = None
        if turn is not None:
            turn.note_overrun()
        self._stop(command[1], turn)

    def _stop(self, pid: int, turn: Turn | None) -> None:
        task = asyncio.create_task(self._stopped(pid, turn))
        self._stopping.add(task)
        task.add_done_callback(self._stopping.discard)

    async def _stopped(self, pid: int, turn: Turn | None) -> None:
        if await asyncio.to_thread(stop_command, pid, self._agent_id):
            return
        logger.warning("Couldn't stop command %s of agent %s", pid, self._agent_id)
        if turn is not None:
            turn.fail(WONT_STOP)
            self._give_up(turn)

"""`FastCommands`: carries out the voice fast path's commands (plan D7) instead of asking main.

The conversation offers every accepted request to `take()` first. A request
the fast-path table matches is queued and never reaches main. The worker
(`run()`) carries the commands out one at a time, the CLI calls off the event
loop, and the hub speaks each answer at high priority. "new" drops requests
queued for main, stops its running voice turn, and clears main. A music
command tells the music pause the user took charge, as main's own music tool
call would, so the hub doesn't undo it when the conversation ends.
"""

import asyncio
import logging

from audiohub.fast import MUSIC_TOOLS, NEW, FastCommand, FastPath

from ..music_pause import AUDIOHUB_TOOL_PREFIX, MusicPause
from .outbox import HUB_SOURCE, KernelSubmit, submit_text
from .turns import MainTurns

logger = logging.getLogger(__name__)

CLEARED_TEXT = "Main is starting a fresh conversation."
CLEAR_FAILED_TEXT = "Sorry, I couldn't clear main. Please try again."


class FastCommands:
    """Matches requests against the fast path and runs the matches. Run `run()` as a task."""

    def __init__(
        self,
        fast: FastPath,
        turns: MainTurns,
        submit: KernelSubmit,
        music_pause: MusicPause | None = None,
    ) -> None:
        """Wire the worker; nothing runs until `run()`.

        Args:
            fast: The command table and its CLI calls.
            turns: Main's turns, which "new" stops and clears.
            submit: Sends the spoken answers to the kernel.
            music_pause: Told about music commands, or None with it off.
        """
        self._fast = fast
        self._turns = turns
        self._submit = submit
        self._music_pause = music_pause
        self._waiting: asyncio.Queue[FastCommand] = asyncio.Queue()

    def take(self, request: str) -> bool:
        """Queue `request` if it is a fast command.

        Returns:
            True when it was taken (it must not go to main), False when it is for main.
        """
        command = self._fast.match(request)
        if command is None:
            return False
        self._waiting.put_nowait(command)
        return True

    async def run(self) -> None:
        """Carry out queued commands forever (until cancelled)."""
        while True:
            command = await self._waiting.get()
            submit_text(self._submit, HUB_SOURCE, await self._carry_out(command), "high")

    async def _carry_out(self, command: FastCommand) -> str:
        """Run one command and return what to say."""
        if command.action == NEW:
            try:
                await self._turns.clear()
            except Exception:
                # Broad on purpose: any daemon failure is only this command's;
                # the user hears it and the hub keeps listening.
                logger.exception("clearing main failed")
                return CLEAR_FAILED_TEXT
            return CLEARED_TEXT
        self._note_music(command)
        return await asyncio.to_thread(self._fast.answer, command)

    def _note_music(self, command: FastCommand) -> None:
        tool = MUSIC_TOOLS.get(command.action)
        if tool is not None and self._music_pause is not None:
            self._music_pause.note_tool_call(AUDIOHUB_TOOL_PREFIX + tool)

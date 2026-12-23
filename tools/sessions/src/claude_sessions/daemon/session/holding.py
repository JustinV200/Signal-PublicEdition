"""HoldingSession: the part of a managed session that a switch of models needs.

The base of ManagedSession, over SessionReader: closing the agent process (one shared task
per close, so Stop waits for the very close a switch started), calling a switch off, ending
a hold without letting a new prompt pass the queue, stop(), and counting an approval request or a
question of the new model as its first answer (daemon.session.hold).
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from claude_sessions.daemon.session.closing import close_quietly
from claude_sessions.daemon.session.hold import Hold, HoldPhase, SwitchNote, move
from claude_sessions.daemon.session.private.launch import stop_waiting
from claude_sessions.daemon.session.queue import DropReason
from claude_sessions.daemon.session.reader import SessionReader
from claude_sessions.daemon.session.record import SessionState
from claude_sessions.daemon.session.turns import READY_STATES

_CALLED_OFF_REASON = "you stopped the switch"


class HoldingSession(SessionReader):
    """A session that can be held for a switch."""

    async def wait_closed(self) -> None:
        """Wait while a crashed or stopped agent is still being closed; at once otherwise.

        After a crash the runner closes the agent before it ends, so is_live stays
        true for a moment after the error state. A restart waits here first.
        """
        if self._closing is not None and not self._closing.done():
            await asyncio.wait({self._closing})
        if self._agent is None and self._runner is not None:
            await asyncio.wait({self._runner})

    async def stop(self, keeps_first: bool = False) -> None:
        """Stop the agent and mark the session stopped. Safe to call when not live.

        It wins over a switch: the switch starts nothing more, and the record is as it was.

        Args:
            keeps_first: Not the owner's Stop (the daemon stops, or the job moves to another
                model): a job still waiting for its first turn stays saved.
        """
        self.stop_count += 1
        is_kept = keeps_first and self._is_first_waiting
        stop_waiting(self.record, is_kept)
        hold = self.hold
        if hold is not None:
            hold.is_over, hold.awaiting = True, None
            hold.settle("stopped")
        self._cancel_held_start()
        if not is_kept:
            self._queue.drop_all(DropReason.STOPPED)
        if not keeps_first:
            self._forget_first_prompts()
        self._stops += 1
        try:
            await self.close_process()
        finally:
            self._stops -= 1
        # Keep a reply the stop cut off, marked interrupted, then leave the turn.
        self._events.interrupt()
        if self.hold is hold:
            self.hold = None  # Held until here: late events had to miss the record.
        self.set_state(SessionState.STOPPED)
        self._events.end_turn()

    async def close_process(self) -> None:
        """Close the agent process and end its reader; returns once the process is gone.

        A second caller while a close runs waits for that same close.
        """
        if self._closing is None or self._closing.done():
            # Cleared before any await, so a send meanwhile is refused (or held) instead.
            agent, self._agent = self._agent, None
            self._closing = asyncio.create_task(
                self._close(agent, self._runner), name=f"close-{self.record.id}"
            )
        # Shielded: a cancelled caller must not leave the process half closed.
        await asyncio.shield(self._closing)

    async def _close(self, agent: Any, runner: "asyncio.Task[None] | None") -> None:
        if agent is not None:
            await close_quietly(agent, self.record.id, self.record.is_private)
            if runner is not None and not runner.done():
                runner.cancel()
        # With no agent, the reader is closing a process that failed: cancelling it would
        # leave that process alive.
        if runner is not None and not runner.done():
            await asyncio.wait({runner})

    def call_off(self, hold: Hold) -> None:
        """Stop on a turn, during a switch: the switch is called off. No await in here."""
        hold.is_called_off = True
        if hold.phase is HoldPhase.STARTING:
            hold.settle(_CALLED_OFF_REASON)

    async def end_hold(self, note: SwitchNote) -> None:
        """End a hold on a live agent that keeps its model, and deliver what waited.

        The hold is cleared, the next message taken and the state set before the first
        await, so a new send can't get ahead of the queue.
        """
        self.hold, self.switch_note = None, note
        agent, waiting = self._agent, None
        if agent is not None and self.record.state in READY_STATES and self._has_place():
            waiting = self._queue.pop()
        if waiting is None:
            self.publish_state()
            self._hold()
            return
        await self._deliver_waiting(agent, waiting)

    def give_up(self, reason: str) -> None:
        """No model could be started: drop what waits and enter the error state."""
        self._queue.drop_all(DropReason.CRASHED)
        self._fail(reason)

    def publish_state(self) -> None:
        """Publish the current state again, so trees read the switch line afresh."""
        self._events.state(self.record.state.value, self.record.error)

    def _answering(
        self, hold: Hold, ask: Callable[[Any], Awaitable[Any]]
    ) -> Callable[[Any], Awaitable[Any]]:
        """`ask` (an approval or a question) of the new process, counted as its answer.

        It may come before its tool call shows as an event, and can wait past the limit.
        """

        async def asked(request: Any) -> Any:
            if self.hold is hold and hold.awaiting is not None:
                move(self)
            return await ask(request)

        return asked

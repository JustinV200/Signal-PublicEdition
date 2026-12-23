"""TurnStarter: starts an agent's turns, or holds them in throttled mode.

The base of SessionReader (reader.py). A turn that may not start yet stays in the
agent's PromptQueue, the agent stays idle, and daemon.throttled_mode starts it
once another agent's turn ends. While a new conversation waits for its first turn, its
prompts are also saved on the record, or for a private agent in its own job. They are
erased only when that turn began or the owner stopped or removed the agent; while the first
may have gone out (is_sending_first) nothing sends it again until the owner says so.
daemon.lifecycle.start_saved starts it again with them.
"""

import asyncio
from collections.abc import Sequence

from claude_sessions.agents import AgentSession
from claude_sessions.daemon.events import AgentPublisher
from claude_sessions.daemon.session.deps import SessionDeps
from claude_sessions.daemon.session.hold import Hold
from claude_sessions.daemon.session.private.launch import keep_waiting
from claude_sessions.daemon.session.queue import DropReason, PromptQueue, QueuedPrompt, send_item
from claude_sessions.daemon.session.record import AgentRole, SessionRecord, SessionState
from claude_sessions.daemon.throttled_mode import THROTTLED_MODE_EVENT

# States in which a live session accepts a new prompt.
READY_STATES = frozenset({SessionState.IDLE, SessionState.ERROR})
# Main must always answer, and rooms' runs have a limit of their own.
_COUNTED_ROLES = frozenset({AgentRole.MANAGER, AgentRole.ADOPTED})


class TurnStarter:
    """Delivers prompts as throttled mode allows; SessionReader sets the fields."""

    record: SessionRecord
    is_live: bool
    _deps: SessionDeps
    _events: AgentPublisher
    _queue: PromptQueue
    _agent: AgentSession | None
    _is_interrupting: bool
    hold: Hold | None
    # The agent process is up and takes prompts (agent.start() returned).
    _is_started: bool
    # A new conversation's first prompt is still in the queue, and saved.
    _is_first_waiting: bool
    # The task _start_held made last.
    _held_start: asyncio.Task[None] | None
    _running: QueuedPrompt | None

    @property
    def waits_turn(self) -> bool:
        """True while its next prompt waits because enough other agents work (during a switch
        of models it waits for that instead)."""
        is_ready = self.is_live and self.hold is None and self.record.state in READY_STATES
        return is_ready and len(self._queue) > 0

    @property
    def has_unsent_job(self) -> bool:
        """True while its first message waits, or may not have arrived."""
        is_ready = self.record.state in READY_STATES
        return self._is_first_waiting or (is_ready and bool(self.record.first_prompts))

    @property
    def next_turn_id(self) -> str | None:
        """The turn id of the next queued prompt, or None."""
        return self._queue.next_turn_id

    @property
    def last_queued_id(self) -> str | None:
        """The turn id of the prompt queued last, or None."""
        return self._queue.last_turn_id

    @property
    def _is_counted(self) -> bool:
        """Whether throttled mode applies: not to one open elsewhere, whose turns aren't ours."""
        return self.record.role in _COUNTED_ROLES and self._deps.can_control

    def _may_start(self) -> bool:
        """Whether a turn may start now, rather than wait behind this or other agents' prompts."""
        is_ready = self.record.state in READY_STATES and not len(self._queue)
        return is_ready and self._has_place()

    def _has_place(self) -> bool:
        """Whether throttled mode lets this agent work now."""
        return not self._is_counted or self._deps.throttled_mode.may_start()

    def _report_state(self) -> None:
        """Tell throttled mode about a changed state."""
        if self._is_counted:
            state = self.record.state
            is_gone = state is SessionState.STOPPED or self._agent is None
            is_working = state is SessionState.WORKING
            self._deps.throttled_mode.follow(
                self.record.id, is_working, not is_working and not is_gone
            )

    def _first_turn(self, prompt: str, is_new: bool, more: Sequence[str] | None) -> str | None:
        """Begin the launch's first turn, or queue its prompts to wait for a place, and save.

        Args:
            prompt: The launch's prompt.
            is_new: A new conversation: while its prompts wait, they are saved.
            more: See ManagedSession.launch.

        Returns:
            The prompt for the runner to send, or None when it waits in the queue.
        """
        self._running = None
        if more is None and self._has_place():
            self._events.start_turn()
            self.set_state(SessionState.WORKING)
            return prompt
        self._queue_all([prompt, *(more or ())])
        self._is_first_waiting = is_new
        self.record.is_sending_first = False
        self._keep_first_prompts()
        self.set_state(SessionState.IDLE)
        return None

    def _queue_all(self, prompts: list[str]) -> None:
        """Queue these; those the last process left waiting keep their place and turn ids."""
        waiting = self._queue.messages()
        if prompts[: len(waiting)] != waiting:
            self._queue.drop_all(DropReason.STOPPED)
            waiting = []
        for text in prompts[len(waiting) :]:
            self._queue.add(text)

    def _keep_first_prompts(self) -> None:
        """The queue changed: save it, if this agent still waits for its first turn."""
        if not self._is_first_waiting:
            return
        if self.record.is_private:  # Its words may only go in its own file.
            keep_waiting(self.record, self._queue.messages())
        else:
            self.record.first_prompts = self._queue.messages()
        self._deps.on_change()

    def _first_was_delivered(self) -> None:
        """The agent answered or ended the turn: if a saved first prompt was out, it arrived."""
        if self.record.is_sending_first:
            self._forget_first_prompts()

    def _forget_first_prompts(self) -> None:
        """Erase the saved prompts: they were delivered, or the owner stopped the agent."""
        self._is_first_waiting = False
        if self.record.first_prompts:
            self.record.first_prompts, self.record.is_sending_first = [], False
            self._deps.on_change()

    def _hold(self) -> None:
        """Wait for a place, if an idle agent has a prompt queued. Safe to call again.

        Nothing while the agent still starts up: the runner calls it once it has.
        """
        if self.waits_turn and self._is_started:
            self._deps.throttled_mode.hold(self.record.id, self._start_held)
            # Its state doesn't change, so the console needs this to show that it waits.
            self._deps.bus.publish(self.record.id, None, THROTTLED_MODE_EVENT, {})

    def _start_held(self) -> None:
        """Throttled mode gave this agent a place: start its next turn in the background."""
        self._held_start = asyncio.create_task(
            self._start_next(), name=f"held-turn-{self.record.id}"
        )

    def _cancel_held_start(self) -> None:
        """Its process is going: a send still under way mustn't end up on the next one."""
        if self._held_start is not None:
            self._held_start.cancel()

    async def _start_next(self) -> None:
        """Deliver the next queued prompt, or give the place back when that can't be done now."""
        # Not started: stopped and launched again since it got the place.
        agent = self._agent if self.waits_turn and self._is_started else None
        waiting = self._queue.pop() if agent is not None else None
        if agent is None or waiting is None:
            self._report_state()
            return
        await self._deliver_waiting(agent, waiting)

    async def _after_turn(self, agent: AgentSession) -> None:
        """A turn ended: start the next queued prompt, or hold it."""
        if not len(self._queue):
            return
        if not self._has_place():
            self._hold()
            return
        waiting = self._queue.pop()
        if waiting is not None:
            # A failed send puts the session in error itself; keep reading.
            await self._deliver_waiting(agent, waiting)

    async def _deliver_waiting(self, agent: AgentSession, waiting: QueuedPrompt) -> None:
        """_deliver for a queued prompt: one that can't be sent is published as dropped."""
        if await self._deliver(agent, waiting) is not None:
            self._queue.put_back(waiting)
            self._queue.drop_all(DropReason.SEND_FAILED)

    async def _deliver(self, agent: AgentSession, waiting: QueuedPrompt) -> Exception | None:
        """Start the prompt's (or control command's) turn and send it.

        A saved first prompt is marked as being sent before it goes out, and erased only once
        the agent answers (_first_was_delivered): some agents' send returns before the message
        has left. If it fails or anything dies in between, the text and the mark stay.

        Returns:
            None, or the send's error (the session is then in error, the queue dropped).
        """
        self._events.start_turn(waiting.turn_id)
        # An interrupt that landed with no turn running must not mark this new turn.
        self._is_interrupting = False
        self._running = waiting
        if waiting.is_message:
            self._is_first_waiting = False
            self.record.is_sending_first = bool(self.record.first_prompts)
        self.set_state(SessionState.WORKING)  # Saves the mark too.
        try:
            await send_item(agent, waiting)
        except Exception as error:
            self._fail(f"sending the prompt failed: {error}")
            self._queue.drop_all(DropReason.SEND_FAILED)
            return error
        return None

    def set_state(self, state: SessionState) -> None:
        """Change the state (SessionReader)."""
        raise NotImplementedError

    def _fail(self, detail: str) -> None:
        """Enter the error state (SessionReader)."""
        raise NotImplementedError

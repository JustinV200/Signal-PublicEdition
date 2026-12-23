"""ManagedSession: one headless agent session the daemon drives, and the commands on it.

Life of a session: launch() opens an AgentSession through the adapter (Claude
Code's is agents/claude/) and starts the runner task (reader.py), which reads
every event until the agent process exits. That one reader serves all turns,
including turns the agent starts by itself when a background agent finishes,
so nothing stalls the agent's output.
send() writes further prompts, or queues them while a turn runs (queue.py);
the reader delivers the next one each time a turn ends. control() compacts or
clears the conversation the same way, ahead of waiting prompts. interrupt()
stops the running turn, which then ends as interrupted rather than failed;
set_model() switches the model and commands() lists the agent's commands
(commanding.py); stop() closes the session. While a switch of models holds the session
(hold.py), only the switch starts a process, sends wait in the queue, compact, clear and
/model are refused, interrupt() calls the switch off and stop() ends it.
Tool calls that need approval go to the Approver
(see approval_gate.py), and turn ends, failures and approval waits are
announced through the Notifier. Every event, state change and note is also
published to the event bus, stamped with the turn id of the prompt being
answered (daemon.events.AgentPublisher).
"""

import asyncio
import dataclasses
from collections.abc import Sequence

from claude_sessions.agents import AgentSession, LaunchSpec
from claude_sessions.daemon.events import new_turn_id
from claude_sessions.daemon.session.checking import task_while_starting
from claude_sessions.daemon.session.commanding import CommandingSession
from claude_sessions.daemon.session.errors import NOT_BEGUN_WORDS, SessionError
from claude_sessions.daemon.session.hold import SWITCHING_WORDS, Hold
from claude_sessions.daemon.session.private.launch import guard, hold_start, private_spec
from claude_sessions.daemon.session.queue import Control, DropReason, QueuedPrompt, Sent
from claude_sessions.daemon.session.record import AgentRole, SessionRecord, SessionState
from claude_sessions.daemon.session.room_policy import stored_room_policy
from claude_sessions.daemon.session.turns import READY_STATES
from claude_sessions.daemon.session.work import REVIEW_JOB
from claude_sessions.models import ModelRefused
from claude_sessions.roles import REVIEWER_HELPER_ROLE


def launch_role(record: SessionRecord) -> str:
    """The role an agent launches with: a reviewing helper has its own limits."""
    is_reviewer = record.role is AgentRole.HELPER and record.work.job == REVIEW_JOB
    return REVIEWER_HELPER_ROLE if is_reviewer else record.role.value


class ManagedSession(CommandingSession):
    """One managed session: its record, and while live, its agent session and runner task."""

    @property
    def pending_approval(self) -> str | None:
        """The description of the tool call waiting for approval, if any."""
        return self._gate.pending_description

    @property
    def queued_count(self) -> int:
        """How many prompts wait for the running turn to end."""
        return len(self._queue)

    @property
    def can_control(self) -> bool:
        """True when compact and clear can be sent (not while adopted and open elsewhere)."""
        return self._deps.can_control

    @property
    def agent(self) -> AgentSession | None:
        """The live agent session, or None; room runs keep it to confirm its close."""
        return self._agent

    @property
    def turn_id(self) -> str | None:
        """The running turn's id, or None (idle, or a turn the agent started itself)."""
        return self._events.turn_id

    def launch(
        self,
        prompt: str,
        spec: LaunchSpec,
        hold: Hold | None = None,
        keeps_queue: bool = False,
        more: Sequence[str] | None = None,
    ) -> None:
        """Start the agent in the background and send the first prompt. Returns at once.

        While throttled mode is on and enough agents work, the prompt is queued instead. A
        switch of models never waits: the hold would then wait for a turn that waits for it.

        Args:
            prompt: The first user message.
            spec: Where and how to launch (new session id or resume).
            hold: The switch launching the new model: the record stays as it is until that
                model answers, and waiting messages are kept.
            keeps_queue: A switch going back: keep the waiting messages, and end this
                first turn quietly.
            more: The later prompts of a job that was saved before its first turn (maybe
                none): all of it is queued. None for any other launch. See
                daemon.lifecycle.start_saved, the only caller that passes it.

        Raises:
            SessionError: The session is already live or held by a switch, or the rules
                refuse its model.
            PermissionModeError: spec's permission mode isn't allowed.
        """
        if hold is not self.hold:
            raise SessionError(SWITCHING_WORDS)  # The last line of defence.
        if self.is_live:
            raise SessionError(f"Session {self.record.id} is already running; use send instead.")
        # Every launch (create, resume, restart, clear) takes the role from the record, so
        # main always gets its prompt and tool limits whichever path started it.
        # A room agent's tool limits come from its stored policy, so a resume can't loosen them.
        room = stored_room_policy(self.record)
        spec = dataclasses.replace(
            spec,
            role=launch_role(self.record),
            agent_id=self.record.id,
            room=room,
            job=self.record.work.job,
        )
        decide, ask = self._gate.decide, self._gate.ask
        if hold is not None:
            decide, ask = self._answering(hold, decide), self._answering(hold, ask)
        spec = private_spec(self.record, spec, self._deps.private_root)
        try:
            agent = self._deps.adapter.open(spec, decide, ask, self._gate.log_call)
        except ModelRefused as error:
            # As a SessionError, so every caller that restarts agents already handles it.
            raise SessionError(str(error)) from error
        self._agent = agent = guard(self.record, agent, spec.model)
        if hold is not None:
            hold.awaiting = agent
        elif not keeps_queue and more is None:
            self._queue.drop_all(DropReason.STOPPED)  # Normally empty: stop() already did.
        self._is_interrupting = self._is_started = self._is_first_waiting = False
        # A new Claude session has cost nothing; a resumed one reports its old cost again,
        # so it starts from what was counted (see cost.py).
        if spec.resume is None and hold is None:
            self.record.cli_total_usd = 0.0
        self._cost.restart(0.0 if hold is not None else self.record.cli_total_usd)
        self.record.error = None
        self.task_before_start = task_while_starting(self.record, spec.model)
        self.launched_at = self._deps.clock()
        first: str | None = prompt
        if hold is not None or keeps_queue:
            turn_id = self._events.start_turn()
            self._running = QueuedPrompt(turn_id, prompt, is_quiet=True) if keeps_queue else None
            self.set_state(SessionState.WORKING)
        else:
            first = self._first_turn(prompt, spec.resume is None, more)
        run = self._run(agent, first)
        self._runner = asyncio.create_task(run, name=f"session-{self.record.id}")

    async def send(
        self,
        prompt: str,
        interrupt: bool = False,
        is_quiet: bool = False,
        hold: Hold | None = None,
    ) -> Sent:
        """Send a follow-up prompt: at once when idle, else queued until the running turn ends
        (or, in throttled mode, until this one has a place: daemon.throttled_mode).

        Args:
            prompt: The user message.
            interrupt: Stop & send: stop the running turn and put this prompt first in the queue.
            is_quiet: End its turn without a "finished" note (the daemon's own prompts).
            hold: The switch asking the old model for its notes; every other send waits in
                the queue while a switch holds the session, and stops nothing.

        Returns:
            The prompt's turn id and whether it was queued.

        Raises:
            SessionError: The session isn't live (resume it), or sending or interrupting failed.
        """
        held = self.hold
        if held is not None and held is not hold and not held.is_over:
            return self._queue.add(prompt, is_first=interrupt, is_quiet=is_quiet)
        agent = self._live_agent()
        if hold is not None and self.record.state not in READY_STATES:
            # Queued, it would wait for the hold that waits for it.
            raise SessionError("it started working again")
        if hold is not None or self._may_start():
            waiting = QueuedPrompt(new_turn_id(), prompt, is_quiet=is_quiet)
            return await self._send_now(agent, waiting)
        sent = self._queue.add(prompt, is_first=interrupt, is_quiet=is_quiet)
        self._keep_first_prompts()
        self._hold()
        if interrupt:
            try:
                await self.interrupt()
            except SessionError:
                # Refused, so take the prompt back (a retry mustn't send it twice), unless
                # the reader already took it: then it is on its way and the send succeeded.
                if self._queue.remove(sent.turn_id):
                    raise
        return sent

    async def control(self, control: Control, then_prompt: str | None = None) -> Sent:
        """Compact or clear the conversation: at once when idle, else first in the queue.

        It goes ahead of waiting prompts, so they run on the smaller context.
        Its turn ends without a "finished" note.

        Args:
            control: What to do.
            then_prompt: A prompt to deliver right after it (a clear's handoff), ahead
                of any other waiting prompt.

        Returns:
            The control turn's id and whether it was queued.

        Raises:
            SessionError: The session isn't live or can't be controlled (nothing is
                queued then), or sending the command failed.
        """
        self._refuse_while_switching()
        agent = self._live_agent()
        self.require_control()
        may_start = self._may_start()
        if then_prompt is not None:
            self._queue.add(then_prompt, is_first=True)
        if may_start:
            return await self._send_now(agent, QueuedPrompt(new_turn_id(), "", control))
        sent = self._queue.add("", is_first=True, control=control)
        self._hold()
        return sent

    async def interrupt(self) -> None:
        """Stop the running turn; it ends as interrupted (not failed) and the queue moves on.

        Does nothing when no turn runs (idle, or not live). During a switch it calls the
        switch off; a notes turn still running is stopped too.

        Raises:
            SessionError: The agent couldn't be interrupted.
        """
        hold = self.hold
        if hold is not None:
            if hold.is_over:
                return
            self.call_off(hold)
            if hold.has_let_go:
                return  # No turn of the old model runs.
        await self.interrupt_turn()

    async def interrupt_turn(self) -> None:
        """Stop the running turn only, leaving any switch as it is (see interrupt).

        Raises:
            SessionError: The agent couldn't be interrupted.
        """
        if not self.is_live or self._agent is None or self.record.state in READY_STATES:
            return
        self._is_interrupting = True
        try:
            await self._agent.interrupt()
        except Exception as error:
            self._is_interrupting = False
            raise SessionError(f"Couldn't interrupt session {self.record.id}: {error}") from error
        if hold_start(self.record):
            self._deps.on_change()

    def require_control(self) -> None:
        """Refuse up front when the agent can't compact or clear.

        Raises:
            SessionError: It is an adopted session still open in VS Code or a terminal, or
                it still waits for its first message.
        """
        if self.has_unsent_job:
            raise SessionError(NOT_BEGUN_WORDS)
        if not self.can_control:
            raise SessionError(
                f"Agent {self.record.id} is open in VS Code or a terminal, so it can't be "
                "compacted or cleared from here; close it there and resume it to take it over."
            )

    async def _send_now(self, agent: AgentSession, waiting: QueuedPrompt) -> Sent:
        """Deliver to an idle session; raises SessionError when the send failed."""
        error = await self._deliver(agent, waiting)
        if error is not None:
            raise SessionError(f"Couldn't send to session {self.record.id}: {error}") from error
        return Sent(waiting.turn_id, queued=False)

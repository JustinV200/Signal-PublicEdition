"""SessionReader: the reading half of a managed session, the base of ManagedSession.

One runner task per live session starts the agent, sends the first prompt and
then reads every event until the agent process exits. Each event updates the
record and is published to the bus; each turn end records cost and outcome,
announces it and has the next queued prompt or control command delivered (turns.py).
ManagedSession (managed.py) adds the commands: launch, send, interrupt, stop, ...

While a switch of models holds the session (hold.py), events and failures of the new
process count only as the hold says: the record changes at its first answer.
"""

import asyncio
import logging

from signal_hub_notify import HubNote

from claude_sessions.agents import (
    AgentEvent,
    AgentSession,
    AssistantText,
    Compacted,
    ContextUsage,
    PlanUsage,
    QuestionAsker,
    SessionIdentified,
    SubagentEvent,
    ToolUse,
    TurnEnded,
)
from claude_sessions.daemon.events import AgentPublisher, context_pct
from claude_sessions.daemon.session.approval_gate import ApprovalGate
from claude_sessions.daemon.session.checking import start_checked
from claude_sessions.daemon.session.closing import close_quietly
from claude_sessions.daemon.session.cost import CostMeter
from claude_sessions.daemon.session.deps import SessionDeps
from claude_sessions.daemon.session.errors import SessionError, agent_exited_words
from claude_sessions.daemon.session.hold import Hold, SwitchNote, failed_note, is_answer, move
from claude_sessions.daemon.session.named_launch import OneAtATime
from claude_sessions.daemon.session.private.launch import note_started
from claude_sessions.daemon.session.private.notes import failed_note as failed_voice_note
from claude_sessions.daemon.session.private.notes import finished_note
from claude_sessions.daemon.session.queue import Control, DropReason, PromptQueue, QueuedPrompt
from claude_sessions.daemon.session.record import AgentRole, SessionRecord, SessionState
from claude_sessions.daemon.session.recording import SessionRecording
from claude_sessions.daemon.session.turns import READY_STATES, TurnStarter
from claude_sessions.models import codex_limits

logger = logging.getLogger(__name__)

# Never announced: main's reply reaches the owner, a room agent's or request's goes to its room
# (peer-shaped text isn't read aloud), and a helper's, failures included, to its manager.
_QUIET_ROLES = (AgentRole.MAIN, AgentRole.ROOM_AGENT, AgentRole.ROOM_REQUEST, AgentRole.HELPER)
# Whether the reply to a fired wait ("[Signal wait]" prompt) counts as a new chat message
# (Home's recency and unread). Set False to leave those replies out (brief D67).
COUNT_WAIT_REPLIES = True
WAIT_MARKER = "[Signal wait]"


class SessionReader(TurnStarter, SessionRecording):
    """A session's record, its agent while live, and the runner task reading it."""

    stop_count = 0  # Times stop() was asked for (daemon.fallback: a Stop wins over a move).
    stop_presses = 0  # Times someone pressed Stop, on it or its turn (refuse_stopped).
    chat_count = 0  # Times a named manager's chat was started anew (daemon.named.old_chat).
    was_interrupted = False  # The last turn that ended was cut off.
    task_before_start: str | None = None  # See checking.py.

    def __init__(self, record: SessionRecord, deps: SessionDeps) -> None:
        """Wrap a record. Nothing runs until ManagedSession.launch().

        Args:
            record: The session's metadata; updated in place as it runs.
            deps: Shared collaborators.
        """
        self.record = record
        self._deps = deps
        self._events = AgentPublisher(deps.bus, record.id)
        if record.is_private:
            deps.bus.private_ids.add(record.id)
        if record.named:
            deps.bus.named_ids.add(record.id)
        self._gate = ApprovalGate(
            record,
            deps.approver,
            deps.notifier,
            self.set_state,
            deps.questions,
            deps.listed_commands,
        )
        self._agent: AgentSession | None = None
        self._runner: asyncio.Task[None] | None = None
        # The close under way or last made (holding.py), and how many Stops are waiting on it.
        self._closing: asyncio.Task[None] | None = None
        self._stops = 0
        # A switch of models under way, and the line the last one left.
        self.hold: Hold | None = None
        self.switch_note: SwitchNote | None = None
        self.launched_at = 0.0  # When the process running now was launched.
        self._is_interrupting = False  # Set by interrupt() until the turn it cut off ends.
        self._is_started = self._is_first_waiting = False
        self._held_start: asyncio.Task[None] | None = None
        # The queued item whose turn runs (None: the first prompt, or a turn the agent
        # started itself). A control or quiet item's turn end isn't announced.
        self._running: QueuedPrompt | None = None
        self._queue = PromptQueue(record.id, self._events)
        self._cost = CostMeter()
        # A named manager's (named_launch.py): the instructions its process was started with,
        # those last read from the owner's settings, and its lock.
        self.launched_instructions: str | None = None
        self.known_instructions: str | None = None
        self.turn_lock = OneAtATime()

    def ask_through(self, room_ask: QuestionAsker) -> None:
        """Send this room session's questions to room_ask (see ApprovalGate.ask)."""
        self._gate.room_ask = room_ask

    @property
    def is_live(self) -> bool:
        """True while the runner task (and so the agent process) is up or being closed."""
        if self._stops or (self._closing is not None and not self._closing.done()):
            return True
        return self._runner is not None and not self._runner.done()

    def set_state(self, state: SessionState) -> None:
        """Change the state, stamp the time and persist.

        Args:
            state: The new state.
        """
        self.record.state = state
        self.record.updated_at = self._deps.clock()
        self._deps.on_change()
        self._events.state(state.value, self.record.error)
        self._report_state()

    async def _run(self, agent: AgentSession, prompt: str | None) -> None:
        """The runner: start, send the first prompt (None: it waits for a place in the queue),
        then read until the agent exits."""
        # A process the daemon let go (stop, switch) isn't `self._agent`: its end is no failure.
        try:
            await start_checked(agent, self.record, self.task_before_start, self.publish_state)
            if self._agent is not agent:
                return
            self._is_started = True
            if prompt is None:
                self._hold()
            else:
                await agent.send(prompt)
            async for event in agent.events():
                self._apply(agent, event)
                is_next = self.hold is None and self._agent is agent
                if is_next and isinstance(event, TurnEnded):
                    await self._after_turn(agent)
            if self._agent is agent:
                self._fail(agent_exited_words(self.record.model))
        except SessionError as error:
            # The adapter's own account of why the agent ended (an adopted session
            # closed in VS Code), worded for the owner: no traceback needed.
            if self._agent is agent:
                self._fail(str(error))
        except Exception as error:
            if self._agent is agent:
                # A private agent's error may quote its text: the id alone is logged.
                detail = not self.record.is_private
                logger.error("Session %s failed", self.record.id, exc_info=detail)
                self._fail(f"{type(error).__name__}: {error}")
        finally:
            if self._agent is agent:
                # Make sure a failed agent process doesn't linger.
                self._agent = None
                self._cancel_held_start()
                self._report_state()  # Gone, so it leaves throttled mode's line.
                # A saved job stays queued under its turn ids for the next launch.
                if self.hold is None and not self._is_first_waiting:
                    self._queue.drop_all(DropReason.CRASHED)
                await close_quietly(agent, self.record.id, self.record.is_private)

    def _apply(self, agent: AgentSession, event: AgentEvent) -> None:
        """Update the record for one event from the reader, and publish it.

        Deltas, tool calls and subagent events are only published. Context
        use and compactions also land on the record, before publishing, so
        context management (daemon.context) reads current values off it.
        """
        if self.hold is not None and self.hold.awaiting is agent and is_answer(event):
            move(self)  # Before anything else handles it: what follows is ordinary.
        # The record is the old conversation's until the switch ends.
        has_let_go = self.hold is not None and self.hold.has_let_go
        if isinstance(event, PlanUsage):
            # Account-wide, not about this session: the bus consumers don't know it.
            # The usage tool counts Claude's plan; Codex's reading stays in memory.
            if event.provider != "claude":
                codex_limits.remember(event.windows)
            elif self._deps.usage_reporter is not None:
                self._deps.usage_reporter.report_windows(event.windows)
            return
        call = event.inner if isinstance(event, SubagentEvent) else event
        if isinstance(call, ToolUse):
            self._mark_skill_load(call)
        if isinstance(event, AssistantText):
            self.record.add_text(event.text)
            if self.record.state in READY_STATES and not has_let_go:
                # Text while idle is a turn the agent started itself (a background agent
                # finished); its events carry no turn id.
                self.set_state(SessionState.WORKING)
        elif isinstance(event, ContextUsage) and not has_let_go:
            self.record.ctx_pct = context_pct(event.tokens, event.window)
        elif isinstance(event, Compacted) and not has_let_go:
            self.record.compaction_count += 1
            # Unknown until the next turn reports it; the old figure would re-trigger a compact.
            self.record.ctx_pct = None
        # Before _end_turn, so a reply cut off by a failed turn is published before the error.
        self._events.publish(event)
        # Output shows the agent has its prompt; a session id alone can come before it.
        if isinstance(event, AssistantText | ToolUse) and note_started(self.record):
            self._deps.on_change()
        if isinstance(event, AssistantText) or is_answer(event):
            self._first_was_delivered()
        if isinstance(event, SessionIdentified):
            if not has_let_go and self.record.cli_total_usd is None:  # See first_total.
                self.record.cli_total_usd = self._cost.total_usd
            self._set_claude_session_id(event.session_id, agent)
        elif isinstance(event, TurnEnded):
            self._end_turn(agent, event)
            self._events.end_turn()

    def _end_turn(self, agent: AgentSession, event: TurnEnded) -> None:
        """Record cost and outcome of a turn, and announce it (not when the owner cut it off)."""
        if not event.is_error:  # A failed first turn keeps the prompt to send again.
            note_started(self.record)  # set_state below saves it.
        self._set_claude_session_id(event.session_id, agent)
        added = self._cost.added(event.session_total_cost_usd)
        self.record.cost_usd += added  # The money was spent, whoever's turn it was.
        if added > 0 and self._deps.usage_reporter is not None:
            self._deps.usage_reporter.add_cost(added)
        if self.hold is not None and self.hold.has_let_go:
            # Only the awaited process's failure counts, and it is the switch's to act on.
            if agent is self.hold.awaiting and event.is_error:
                self.hold.settle(event.error_detail or "the turn failed")
            return
        self.record.cli_total_usd = self._cost.total_usd
        self.was_interrupted, self._is_interrupting = self._is_interrupting, False
        if self.was_interrupted:  # The owner stopped the turn, so it did begin.
            self._first_was_delivered()
        running, self._running = self._running, None
        if event.is_error and not self.was_interrupted:
            self._fail(event.error_detail or "the turn failed")
            return
        self.record.error = None
        if running is not None and running.control is Control.CLEAR and not event.is_error:
            # A fresh conversation: its compactions and context use start over. Reset here,
            # not when the clear was asked for, so a turn still ahead of it can't re-trigger.
            self.record.compaction_count, self.record.ctx_pct = 0, None
        # A compact, a clear or the daemon's own prompt has no "finished" note.
        is_quiet = running is not None and (running.control is not None or running.is_quiet)
        final_text = event.final_text or (self.record.last_texts or [""])[-1]
        is_wait_turn = running is not None and running.prompt.startswith(WAIT_MARKER)
        is_counted = not event.is_error and not is_quiet and final_text.strip()
        if is_counted and (COUNT_WAIT_REPLIES or not is_wait_turn):
            # Before set_state, so its save persists the count and the state event's tree
            # refresh already sees it. Main's replies count too (only the note skips main).
            self.record.note_message(self._deps.clock())
        self.set_state(SessionState.IDLE)
        # _QUIET_ROLES' replies reach whoever reads them another way; main's would be said twice.
        if event.is_error or is_quiet or self.record.role in _QUIET_ROLES:
            return
        self._announce(finished_note(self.record, final_text))

    def _fail(self, detail: str) -> None:
        """Enter the error state and announce it, keeping any cut-off reply; ends the turn.

        During a switch, a failure of the new model only ends the switch's wait: no state,
        no note, nothing dropped. One of the old model, writing notes, ends the hold first,
        so main's keeper isn't refused its restart.
        """
        hold = self.hold
        said = "(private)" if self.record.is_private else detail
        if hold is not None and hold.has_let_go:
            if hold.awaiting is not None:
                logger.warning("Session %s: the new model failed: %s", self.record.id, said)
                hold.settle(detail)
            return
        if hold is not None and not hold.is_over:
            self.hold = None
            self.switch_note = failed_note(hold.to_label, hold.from_label, detail)
        logger.warning("Session %s error: %s", self.record.id, said)
        self.record.error = detail
        self._events.interrupt()
        self.set_state(SessionState.ERROR)
        if self.record.role is not AgentRole.HELPER:
            self._announce(failed_voice_note(self.record, detail))
        # Ended after the state and note, so they still carry the failed turn's id.
        self._events.end_turn()

    def _announce(self, note: HubNote) -> None:
        """Send a voice note to the hub and publish it to the bus."""
        self._deps.notifier.post(note)
        self._events.note(note)

"""A switch of one agent to another source, as the session holds it (daemon.lifecycle.switch).

While a ManagedSession has a Hold, only the switch may start a process and the queue is
kept but not delivered. The new model, its reason and its conversation id wait on the Hold;
move() copies them to the record at the new model's first answer, so the saved record names
the old model and conversation until then and the new ones after, never one of each.
Also the words for the line under the agent's row, during a switch and after one that failed.
"""

import asyncio
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from claude_sessions.agents import (
    AgentEvent,
    AgentSession,
    SubagentEvent,
    TextDelta,
    ToolUse,
    TurnEnded,
)
from claude_sessions.daemon.session.errors import SessionError

if TYPE_CHECKING:
    from claude_sessions.daemon.session.holding import HoldingSession

SWITCHING_WORDS = "It's switching models."
PICKED_WORDS = "You picked it."
FAILED, CALLED_OFF = "failed", "called_off"
# A reason that names a file can't go to a page, which carries no local paths.
_LOCAL_PATH = re.compile(r"[A-Za-z]:[\\/]|\\\\|~[\\/]|(?<![\w.:/])/[^\s/]+/")
PATH_REASON = "an error that names a file (see the sessions log)"


class HoldPhase(StrEnum):
    """Where a switch is."""

    WRITING_NOTES = "writing_notes"  # The old process, in a normal turn.
    STARTING = "starting"  # The old one closing, then the new one until it answers.
    RETURNING = "returning"  # The new one closing; then the old conversation is launched.


@dataclass(eq=False)
class Hold:
    """A switch under way. The record keeps the old model until move()."""

    to_label: str
    from_label: str
    phase: HoldPhase = HoldPhase.WRITING_NOTES
    # What move() copies to the record; set just before the new process is launched.
    model: str | None = None
    model_why: str | None = None
    claude_session_id: str | None = None
    # The new process while its answer is awaited; None before it and before any close.
    awaiting: AgentSession | None = None
    # None: it answered. Text: why it didn't. Made just before the launch.
    outcome: asyncio.Future[str | None] | None = None
    is_called_off: bool = False  # interrupt()
    is_over: bool = False  # stop(): the switch does nothing more
    is_checking: bool = False  # The target's file is being checked, before the notes.

    @property
    def has_let_go(self) -> bool:
        """True once the old process is let go: the record is then left alone."""
        return self.phase is not HoldPhase.WRITING_NOTES

    def settle(self, reason: str | None) -> None:
        """End the wait for the new model: None when it answered, else why it didn't."""
        if reason is not None:
            self.awaiting = None  # Events still buffered behind a failure can't move the agent.
        if self.outcome is not None and not self.outcome.done():
            self.outcome.set_result(reason)


@dataclass(frozen=True)
class SwitchNote:
    """The line left by a switch that didn't move the agent; kept in memory only."""

    to_label: str
    state: str  # FAILED or CALLED_OFF
    text: str


def refuse_switching(session: "HoldingSession | None") -> None:
    """Refuse an operation that would replace or restart a session that is switching models.

    Raises:
        SessionError: It is switching.
    """
    if session is not None and session.hold is not None:
        raise SessionError(SWITCHING_WORDS)


def plain_reason(reason: object) -> str:
    """A reason fit for the line: no full stop at its end, and no local path."""
    text = str(reason).strip().rstrip(".") or type(reason).__name__
    return PATH_REASON if _LOCAL_PATH.search(text) else text


def failed_note(to_label: str, from_label: str, reason: object) -> SwitchNote:
    """The line for a failure or a refusal."""
    text = (
        f"Couldn't switch to {to_label}: {plain_reason(reason)}. "
        f"It keeps {from_label} and its conversation."
    )
    return SwitchNote(to_label, FAILED, text)


def called_off_note(hold: Hold) -> SwitchNote:
    """The line for a switch the owner stopped."""
    text = f"Switch stopped. It keeps {hold.from_label} and its conversation."
    return SwitchNote(hold.to_label, CALLED_OFF, text)


def ending_note(hold: Hold, words: str | None) -> SwitchNote | None:
    """The line a switch ends with here: called off by the owner, or refused by `words`;
    None when it goes on."""
    if hold.is_called_off:
        return called_off_note(hold)
    return None if words is None else failed_note(hold.to_label, hold.from_label, words)


def stuck_note(hold: Hold, reason: object, why: object, notes_name: str) -> SwitchNote:
    """The line when the old model couldn't be started again either."""
    text = (
        f"{failed_note(hold.to_label, hold.from_label, reason).text[:-1]}, but couldn't "
        f"start again: {plain_reason(why)}. Its notes are in {notes_name}."
    )
    return SwitchNote(hold.to_label, FAILED, text)


def switch_view(hold: Hold | None, note: SwitchNote | None) -> dict[str, Any] | None:
    """The tree's `model_switch`: {to_label, state, text}, or None."""
    if hold is not None and not hold.is_over:
        lines = {
            HoldPhase.WRITING_NOTES: f"Switching to {hold.to_label}: writing notes…",
            HoldPhase.STARTING: f"Switching to {hold.to_label}: starting…",
            HoldPhase.RETURNING: (
                f"Switching to {hold.to_label} didn't work: going back to {hold.from_label}…"
            ),
        }
        text = lines[hold.phase]
        if hold.is_checking:
            text = f"Switching to {hold.to_label}: checking the model's file…"
        return {"to_label": hold.to_label, "state": hold.phase.value, "text": text}
    if note is None:
        return None
    return {"to_label": note.to_label, "state": note.state, "text": note.text}


def is_answer(event: AgentEvent) -> bool:
    """Whether an event shows the new model works.

    A whole AssistantText alone doesn't: Claude reports "You've hit your limit" as one, then
    ends the turn as failed.
    """
    if isinstance(event, SubagentEvent):
        event = event.inner
    if isinstance(event, TurnEnded):
        return not event.is_error
    return isinstance(event, TextDelta | ToolUse)


def move(session: "HoldingSession") -> None:
    """The new model answered: the record changes over in one step, and is saved.

    No await in here: a save must see the old model and conversation or the new ones.
    """
    hold, record = session.hold, session.record
    record.model, record.model_why = hold.model, hold.model_why
    record.claude_session_id = hold.claude_session_id
    record.ctx_pct, record.compaction_count, record.cli_total_usd = None, 0, 0.0
    # Never the switch notes: a restart prefers a handoff over the conversation.
    record.last_handoff = None
    session.hold = None
    hold.settle(None)
    # Saved now: a delta saves nothing by itself, and a crash later in this turn
    # must not load the old conversation.
    session.set_state(record.state)

"""Moving a running agent to a model of another source, or to or from an abliterated one
(a hard unit: never two processes, never a lost conversation).

The agent writes notes, its process closes, and a new one starts on the new model in the
same folder from those notes. It keeps its id, name, place, chat and waits. The record names
the old model and conversation until the new model answers (daemon.session.hold.move); if it
doesn't, the old conversation is launched again.

One background task per switch, never cancelled. Stop, Close and shutdown end the hold
(ManagedSession.stop), so after every await the task checks that the hold is still its own
and not over, and does nothing more if it isn't. THE ORDER OF AWAITS IS THE LOCK: every
place marked "no await" must stay without one.
"""

import asyncio
import logging
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.config import load_settings
from claude_sessions.daemon.context import (
    GOING_BACK_PROMPT,
    NEW_MODEL_PROMPT,
    NOTES_REQUEST,
    doc_path,
    forget_band,
    notes_in_prompt,
    write_handoff,
)
from claude_sessions.daemon.lifecycle.switch_checks import (
    look_for,
    read_claude_usage,
    why_file_refused,
    why_not_switchable,
)
from claude_sessions.daemon.session import (
    PICKED_WORDS,
    SWITCHING_WORDS,
    Hold,
    HoldPhase,
    ManagedSession,
    SessionError,
    SwitchNote,
    called_off_note,
    ending_note,
    failed_note,
    model_label,
    plain_reason,
    stuck_note,
)
from claude_sessions.models import ModelRef, ModelRefused, label, parse_ref, read_inputs
from claude_sessions.repos import require_inside_roots

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

# shortcut: both limits are guesses until the run with a real local model; set them from it.
NOTES_LIMIT_S = 10 * 60
ANSWER_LIMIT_S = 10 * 60
SLOW_NOTES_WORDS = "writing its notes took too long"
NO_NOTES_WORDS = "it didn't write its notes"
NO_ANSWER_WORDS = "the model didn't answer in 10 minutes"
CALLED_OFF_WORDS = "you stopped the switch"

# Switches under way; asyncio drops a task that nothing holds.
_tasks: set[asyncio.Task[None]] = set()


async def start_switch(manager: "SessionManager", agent_id: str, model: str) -> dict[str, Any]:
    """Check, then start moving the agent to `model`; returns at once.

    Returns:
        {"state": "started", "label"}.

    Raises:
        SessionError: It can't move now; nothing is changed. The reason also stays under
            the agent's row.
    """
    session = manager.session(agent_id)
    try:
        target = parse_ref(model)
    except ModelRefused as error:
        raise SessionError(str(error)) from error
    inputs = read_inputs()
    usage, (gone, _) = await asyncio.gather(
        read_claude_usage(manager, inputs), look_for(inputs, target)
    )
    # No await from here to setting the hold, so two presses can't both pass.
    inputs = read_inputs()
    words = why_not_switchable(manager, session, target, usage, inputs) or gone
    to_label = label(target, inputs.choices.abliterated.marked)
    from_label = model_label(session.record.model) or "its model"
    if words is not None:
        if session.hold is None:
            session.switch_note = failed_note(to_label, from_label, words)
            session.publish_state()
        raise SessionError(SWITCHING_WORDS if session.hold is not None else words)
    hold = Hold(to_label=to_label, from_label=from_label)
    session.hold, session.switch_note = hold, None
    session.publish_state()
    task = asyncio.create_task(_Switch(manager, session, hold, target).run(), name="switch")
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return {"state": "started", "label": hold.to_label}


class _Switch:
    """One switch, from the notes to its end."""

    def __init__(
        self, manager: "SessionManager", session: ManagedSession, hold: Hold, target: ModelRef
    ) -> None:
        self.manager = manager
        self.session = session
        self.hold = hold
        self.target = target
        self.agent_id = session.record.id
        self.old_conversation = session.record.claude_session_id
        self.notes_file: Path | None = None
        self.is_private = session.record.is_private  # Its errors may quote it: not logged.

    def is_ours(self) -> bool:
        """True while the hold is still this switch's: not stopped, closed or failed."""
        return (
            self.session.hold is self.hold
            and not self.hold.is_over
            and self.session in self.manager.all_sessions()
        )

    async def run(self) -> None:
        """The switch. A bug in it must not hold the agent for ever."""
        try:
            await self._move()
        except Exception as error:
            words = (self.agent_id, self.hold.to_label)
            logger.error("Switching %s to %s failed", *words, exc_info=not self.is_private)
            if not self.is_ours():
                return
            if self.hold.has_let_go:
                await self._go_back(str(error))
            else:
                await self.session.end_hold(self._failed(error))

    def _failed(self, reason: object) -> SwitchNote:
        return failed_note(self.hold.to_label, self.hold.from_label, reason)

    async def _move(self) -> None:
        if not await self._check_file():
            return
        notes = await self._write_notes()
        if not self.is_ours() or not await self._goes_on(None if notes else NO_NOTES_WORDS):
            return
        checked = await self._check_again()
        if checked is None:
            return
        # No await: from here the record is left alone until the hold ends.
        self.hold.phase = HoldPhase.STARTING
        self.session.publish_state()
        await self.session.close_process()
        if not self.is_ours():
            return
        if self.hold.is_called_off:
            await self._go_back(CALLED_OFF_WORDS)
            return
        reason = await self._start_new(
            NEW_MODEL_PROMPT.format(notes=notes_in_prompt(notes, checked[0]))
        )
        if reason is None:
            self._say_moved()
        elif self.is_ours():
            await self._go_back(CALLED_OFF_WORDS if self.hold.is_called_off else reason)

    async def _check_file(self) -> bool:
        """A local target's file, checked before a notes turn is spent on it (see _goes_on)."""
        self.hold.is_checking = True
        self.session.publish_state()
        words = await why_file_refused(read_inputs(), self.target)
        self.hold.is_checking = False
        self.session.publish_state()
        return self.is_ours() and await self._goes_on(words)

    async def _goes_on(self, words: str | None) -> bool:
        """End the hold when the switch was called off or `words` refuses it; else True."""
        note = ending_note(self.hold, words)
        if note is not None:
            await self.session.end_hold(note)
        return note is None

    async def _write_notes(self) -> str:
        """The old model's notes, or "" when its turn gave none.

        Raises:
            SessionError: It took too long, or couldn't be asked.
            OSError: They couldn't be saved.
        """
        state_dir = load_settings().state_dir
        self.notes_file = doc_path(state_dir, self.session.record, self.manager.clock())
        writing = asyncio.ensure_future(
            write_handoff(self.session, self.manager.bus, self.notes_file, NOTES_REQUEST, self.hold)
        )
        done, _ = await asyncio.wait({writing}, timeout=NOTES_LIMIT_S)
        if done:
            return writing.result()
        writing.cancel()
        await asyncio.wait({writing})
        if self.is_ours():
            await self.session.interrupt_turn()
        raise SessionError(SLOW_NOTES_WORDS)

    async def _check_again(self) -> tuple[int | None] | None:
        """The checks again, after the notes.

        Returns:
            (the new model's context,) when it may go on, with no await since the checks;
            None when the hold was ended here or isn't this switch's any more.
        """
        inputs = read_inputs()
        usage, (gone, context), refused_file = await asyncio.gather(
            read_claude_usage(self.manager, inputs),
            look_for(inputs, self.target),
            why_file_refused(inputs, self.target),
        )
        if not self.is_ours():
            return None
        words = (
            why_not_switchable(
                self.manager, self.session, self.target, usage, read_inputs(), is_under_way=True
            )
            or gone
            or refused_file
        )
        return (context,) if await self._goes_on(words) else None

    async def _start_new(self, prompt: str) -> str | None:
        """Launch the new model and wait for its first answer.

        Returns:
            None when it answered (move() has run), else why it didn't.
        """
        record, hold = self.session.record, self.hold
        try:
            # No await up to the launch: a Stop can't come in between.
            cwd = require_inside_roots(record.repo_path, self.manager.repo_roots)
            spec = LaunchSpec(
                cwd, self.target.stored, record.permission_mode, session_id=str(uuid.uuid4())
            )
            hold.model, hold.model_why = self.target.stored, PICKED_WORDS
            hold.claude_session_id = spec.session_id
            hold.outcome = asyncio.get_running_loop().create_future()
            self.session.launch(prompt, spec, hold=hold)
        except Exception as error:
            said = "(private)" if self.is_private else error
            logger.warning("Couldn't start %s on %s: %s", self.agent_id, hold.to_label, said)
            return str(error)
        done, _ = await asyncio.wait({hold.outcome}, timeout=ANSWER_LIMIT_S)
        return hold.outcome.result() if done else NO_ANSWER_WORDS

    def _say_moved(self) -> None:
        note = f"Moved to {self.hold.to_label}. The old conversation is kept: "
        payload = {"text": f"{note}{self.old_conversation}.", "priority": "low"}
        self.manager.publish(self.agent_id, None, "note", payload)
        forget_band(self.agent_id)

    async def _go_back(self, reason: str) -> None:
        """Close the new process and resume the old conversation; nothing on the record moved."""
        session, hold = self.session, self.hold
        hold.awaiting, hold.phase = None, HoldPhase.RETURNING
        session.publish_state()
        try:
            await session.close_process()
            if not self.is_ours():
                return
            await self.manager.refuse_if_open_elsewhere(session.record)
            if not self.is_ours():
                return
            self._resume(reason)
        except Exception as error:
            words = "Couldn't start %s again after a failed switch"
            logger.error(words, self.agent_id, exc_info=not self.is_private)
            if hold.is_over or session not in self.manager.all_sessions():
                return
            name = self.notes_file.name if self.notes_file else "no file"
            session.hold = None
            session.switch_note = stuck_note(hold, reason, error, name)
            session.give_up(plain_reason(error))

    def _resume(self, reason: str) -> None:
        """Launch the record's own model and conversation. No await in here."""
        record = self.session.record
        cwd = require_inside_roots(record.repo_path, self.manager.repo_roots)
        spec = LaunchSpec(
            cwd, record.model, record.permission_mode, resume=record.claude_session_id
        )
        prompt = GOING_BACK_PROMPT.format(label=self.hold.to_label, reason=plain_reason(reason))
        is_called_off = reason == CALLED_OFF_WORDS
        note = called_off_note(self.hold) if is_called_off else self._failed(reason)
        # The hold ends and the launch keeps the queue: nothing can pass the waiting messages.
        self.session.hold, self.session.switch_note = None, note
        self.session.launch(prompt, spec, keeps_queue=True)

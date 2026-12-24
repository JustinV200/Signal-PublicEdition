"""ApprovalGate: routes one session's tool-call approvals to the Approver and tracks the wait.

Local full auto is read on every call, before anyone is asked: when the
Approver is an AutoAllower (the daemon's ApprovalRouter) and full auto is on,
the call is allowed at once and logged to the brief, with no state change or
note (spec 7.4, plan D10). A room session's call that its room doesn't allow is refused
under full auto, the owner's own full auto approves nothing for it, and its questions never
reach this PC's owner. Sessions
stay in their normal permission mode, so the SDK's deny rules still apply first. Turning
full auto off makes running sessions ask again on their next call.

A command on the owner's list of read-only commands (claude_sessions.read_only) runs at once
for every agent but a room's, private jobs included, with or without full auto.

While any approval is pending a working session shows "awaiting_permission"
(with the call's description in status); an idle, stopped or error session
keeps its state, because a wait shown over an idle session would make send()
queue the owner's next prompt with no turn to deliver it. The tree still flags
the call, since daemon/tasks/derive.py reads pending_approval whatever the
state. A high-priority voice note tells the owner to look at the dialog when
that call's dialog is actually shown, not while it waits behind another one.
Once the last pending call is answered the session is back to "working".

Questions from the agent's ask tool come through ask(), not decide(), so they
go to daemon.questions and never reach the full-auto check: full auto never
answers a question (plan D8). While one waits (up to 15 minutes) the session
shows "asking"; "awaiting_permission" wins while a call waits too, and the
session is back to "working" once nothing waits.
"""

from collections.abc import Awaitable, Callable
from pathlib import Path

from signal_hub_notify import Notifier

from claude_sessions.agents import Question, QuestionAsker, ToolCall
from claude_sessions.approvals import (
    OUTSIDE_ROOM_MESSAGE,
    ApprovalRequest,
    Approver,
    AutoAllower,
    CallRecorder,
    CallRefusedError,
    describe_tool_call,
    is_shown_whole,
)
from claude_sessions.daemon.questions import Answers, QuestionRequest, QuestionRouter
from claude_sessions.daemon.session.private.notes import approval_note
from claude_sessions.daemon.session.record import SessionRecord, SessionState
from claude_sessions.daemon.session.room_policy import is_outside_room
from claude_sessions.read_only import ListedCommands
from claude_sessions.roles import MAIN_ROLE, ROOM_ROLES

# A private job's card shows the whole command: what the owner can't see they can't judge.
_WHOLE_DETAIL_CHARS = 20_000
# The states a wait may change; any other (stopped, error, idle) stays as it is.
_WAITING_STATES = frozenset(
    {SessionState.WORKING, SessionState.AWAITING_PERMISSION, SessionState.ASKING}
)


class ApprovalGate:
    """Decides tool calls for one managed session by asking the Approver."""

    def __init__(
        self,
        record: SessionRecord,
        approver: Approver,
        notifier: Notifier,
        set_state: Callable[[SessionState], None],
        questions: QuestionRouter | None = None,
        listed: ListedCommands | None = None,
    ) -> None:
        """Create the gate.

        Args:
            record: The session's record (read for ids, names and the current state).
            approver: Asks the owner.
            notifier: Announces that a call is waiting.
            set_state: Changes and persists the session's state.
            questions: Routes the agent's questions; None (a daemon built without
                it, in tests) skips every question.
            listed: The owner's list of read-only commands; None has none.
        """
        # A room session's questions go here (daemon.rooms sets it); None skips them.
        self.room_ask: QuestionAsker | None = None
        self._record = record
        self._approver = approver
        self._notifier = notifier
        self._set_state = set_state
        self._questions = questions
        self._listed = listed or ListedCommands()
        # The SDK runs each permission request in its own task, so several can overlap.
        self._pending_descriptions: list[str] = []
        self._pending_questions = 0

    @property
    def pending_description(self) -> str | None:
        """The oldest call still waiting for an answer, or None."""
        return self._pending_descriptions[0] if self._pending_descriptions else None

    @property
    def told_commands(self) -> tuple[str, ...]:
        """The owner's read-only commands to name in the agent's prompt. Main has no shell,
        and a room's agent may not run them."""
        role = self._record.role.value
        if role == MAIN_ROLE or role in ROOM_ROLES or self._record.room_policy is not None:
            return ()
        return self._listed.commands(self._record.is_private)

    @property
    def _is_room_full_auto(self) -> bool:
        """Whether the session runs under room full auto; strictly True, as RoomPolicy reads it."""
        return (self._record.room_policy or {}).get("full_auto") is True

    async def ask(self, questions: tuple[Question, ...]) -> Answers:
        """Ask the agent's questions. Matches agents.QuestionAsker.

        A room session's go to room_ask (the member who asked, never this PC's owner),
        also under room full auto.

        Args:
            questions: The questions of one ask-tool call.

        Returns:
            The answers keyed by question text, or None when skipped (or not wired).
        """
        record = self._record
        if record.room_policy is not None or record.role.value in ROOM_ROLES:
            return None if self.room_ask is None else await self._waited(self.room_ask(questions))
        if self._questions is None:
            return None
        request = QuestionRequest(
            session_id=record.id,
            asker_name=record.name or record.repo_name,
            repo_name=record.repo_name,
            questions=questions,
        )
        return await self._waited(self._questions.ask(request))

    async def _waited(self, asking: Awaitable[Answers]) -> Answers:
        """Show the session as asking while this waits."""
        self._pending_questions += 1
        self._show_waiting()
        try:
            return await asking
        finally:
            self._pending_questions -= 1
            self._show_waiting()

    def _request(
        self,
        call: ToolCall,
        description: str,
        on_shown: Callable[[], None] = lambda: None,
        is_whole: bool = False,
    ) -> ApprovalRequest:
        """The call as the approver sees it."""
        record = self._record
        return ApprovalRequest(
            session_id=record.id,
            repo_name=record.repo_name,
            tool_name=call.tool_name,
            description=description,
            on_shown=on_shown,
            is_whole=is_whole,
            room_full_auto=self._is_room_full_auto,
            is_outside_room=is_outside_room(record, call.tool_name),
            is_room=record.room_policy is not None or record.role.value in ROOM_ROLES,
        )

    def _show_waiting(self) -> None:
        """Set the state from what waits now; a stopped, idle or error session is left alone."""
        if self._record.state not in _WAITING_STATES:
            return
        if self._pending_descriptions:
            state = SessionState.AWAITING_PERMISSION
        elif self._pending_questions:
            state = SessionState.ASKING
        else:
            state = SessionState.WORKING
        if state is not self._record.state:
            self._set_state(state)

    def log_call(self, call: ToolCall) -> None:
        """Record a call room full auto allows. Matches agents.CallLogger.

        Raises:
            CallRefusedError: The approver can't record calls.
            OSError: The record couldn't be written.
        """
        request = self._request(call, describe_tool_call(call.tool_name, call.tool_input, None))
        if not isinstance(self._approver, CallRecorder):
            raise CallRefusedError(f"{call.tool_name} couldn't be recorded.")
        self._approver.record_call(request)

    async def decide(self, call: ToolCall) -> bool:
        """Ask the owner about one call. Matches agents.ToolCallDecider.

        Args:
            call: The tool call the CLI wants approved.

        Returns:
            True at once for a command on the owner's read-only list, and under full auto;
            otherwise the Approver's answer.
            Errors propagate; make_can_use_tool denies on them (CallRefusedError with
            its own text).
        """
        is_private = self._record.is_private
        max_detail = _WHOLE_DETAIL_CHARS if is_private else None
        shown = (call.tool_name, call.tool_input, call.title, max_detail)
        description = describe_tool_call(*shown)
        note = approval_note(self._record, description)
        is_whole = is_shown_whole(*shown)
        request = self._request(call, description, lambda: self._notifier.post(note), is_whole)
        # An unpicked MCP tool is never a question for the owner: the hook refuses it first.
        if request.is_outside_room and call.tool_name.startswith("mcp__"):
            raise CallRefusedError(OUTSIDE_ROOM_MESSAGE.format(tool=call.tool_name))
        if not request.is_room and self._is_listed(call):
            return True
        # No auto-allow for a private job, so its outside calls are asked, listed commands aside.
        may_auto = not is_private and isinstance(self._approver, AutoAllower)
        if may_auto and self._approver.auto_allow(request):
            return True
        self._pending_descriptions.append(description)
        self._show_waiting()
        try:
            return await self._approver.approve(request)
        finally:
            self._pending_descriptions.remove(description)
            # A stop while waiting leaves the session stopped, not working.
            self._show_waiting()

    def _is_listed(self, call: ToolCall) -> bool:
        """Whether the call is a command on the owner's read-only list, read at this call."""
        record = self._record
        folder = Path(record.worktree or record.repo_path)
        return self._listed.allows(call.tool_name, call.tool_input, folder, record.is_private)

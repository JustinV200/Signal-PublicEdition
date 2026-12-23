"""ApprovalRouter: picks how each tool call is approved (spec 7.4, plan D8 and D10).

- Full auto on, or the call comes from a room run under room full auto: the call is
  allowed at once (auto_allow, which the approval gate checks before asking anyone). The
  local switch logs it to the brief and never answers for a room; a room's calls are
  recorded from the hook that sees them all (record_call). In a room, only what the room's
  own limits allow; anything else the CLI asks about is refused.
- Fresh viewer presence (a console page is open): the call waits for the
  console card's answer (ConsoleApprover). No voice note: the page is open.
- Otherwise: the desktop dialog, as before. The call is still published as an
  approval event, so main can ask about it in the chat and an `approve` answer
  closes the dialog; the first answer wins, and Deny wins a tie.

Subagent tool calls reach can_use_tool like the session's own calls, so they
are routed the same way.
"""

import asyncio
from dataclasses import dataclass

from claude_sessions.approvals.approver import ApprovalRequest, Approver, CallRefusedError
from claude_sessions.approvals.console_approver import DIALOG_ROUTE, ConsoleApprover
from claude_sessions.approvals.full_auto_log import FullAutoLog, RoomCallLog
from claude_sessions.approvals.full_auto_state import FullAutoSwitch
from claude_sessions.approvals.presence import ViewerPresence

OUTSIDE_ROOM_MESSAGE = (
    "This room doesn't allow {tool}, and full auto only covers what the room allows. "
    "Don't retry it; carry on without it or say what you need it for."
)


@dataclass(frozen=True)
class ApprovalRouter:
    """The daemon's approver; the approvals ops act on its parts.

    Attributes:
        console: Pending approval events and their answers (the approve op).
        dialog: The desktop dialog, used when no console page is open.
        presence: Whether a console page is open (the viewers op).
        full_auto: The full-auto switch (the set_full_auto op).
        full_auto_log: Writes a brief entry per call full auto allowed.
    """

    console: ConsoleApprover
    dialog: Approver
    presence: ViewerPresence
    full_auto: FullAutoSwitch
    full_auto_log: FullAutoLog
    call_log: RoomCallLog | None = None

    def record_call(self, request: ApprovalRequest) -> None:
        """Record a call a room's full auto allows, before it runs (the CallRecorder protocol).

        Raises:
            CallRefusedError: This daemon has nowhere to record it.
            OSError: The record couldn't be written.
        """
        if self.call_log is None:
            raise CallRefusedError(f"{request.tool_name} couldn't be recorded.")
        self.call_log.record(request)

    def auto_allow(self, request: ApprovalRequest) -> bool:
        """Allow the call at once if full auto is on, logging it: the request's room's, or for a
        session that serves no room, the local switch.

        Read on every call, so turning full auto off makes running sessions
        ask again on their next call.

        Args:
            request: The call about to be decided.

        Returns:
            True if full auto allowed it (it is logged: a room's by record_call);
            False if it must be asked about (approve).

        Raises:
            CallRefusedError: Full auto is on, but the call's room doesn't allow it.
        """
        if not (self.full_auto.is_on or request.room_full_auto):
            return False
        if request.is_outside_room:
            raise CallRefusedError(OUTSIDE_ROOM_MESSAGE.format(tool=request.tool_name))
        if request.room_full_auto:
            return True  # Already recorded, from the hook that sees every call.
        if request.is_room:
            return False  # The owner's own full auto approves nothing for a room.
        self.full_auto_log.log(request)
        return True

    async def approve(self, request: ApprovalRequest) -> bool:
        """Ask the owner where they are looking. Matches the Approver protocol.

        Args:
            request: The call to decide.

        Returns:
            True only for Allow; Deny and the timeout deny.
        """
        if self.presence.is_fresh:
            return await self.console.approve(request)
        return await self._dialog_or_chat(request)

    async def _dialog_or_chat(self, request: ApprovalRequest) -> bool:
        """Show the dialog while the call also waits for an approve answer; first one wins."""
        # ConsoleApprover never calls on_shown, so only the dialog posts the voice note.
        dialog = asyncio.create_task(self.dialog.approve(request))
        chat = asyncio.create_task(self.console.wait(request, DIALOG_ROUTE))
        try:
            done, _ = await asyncio.wait({dialog, chat}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            # Cancelling the dialog closes it (signal_confirm kills its child process).
            for task in (dialog, chat):
                task.cancel()
            await asyncio.gather(dialog, chat, return_exceptions=True)
        return all(task.result() for task in done)

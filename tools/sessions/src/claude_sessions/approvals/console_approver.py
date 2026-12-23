"""ConsoleApprover: a tool call waits as an `approval` event until `approve {id, allow}` answers it.

Every call that needs approval is published on the event bus (spec 7.4): the
console shows an Allow/Deny card on the desktop and phone, and main can ask
about it in the chat and relay the answer (plan d06a, d06b). The call waits
for that answer, and the timeout (120 s by default) denies it. When it ends,
an `approval_resolved` event says how, so every card can close.

The chooser also uses wait() beside the desktop dialog, so a call shown as a
dialog can still be answered from the chat; the first answer wins.
"""

import asyncio
import logging
import uuid
from collections.abc import Callable
from typing import Any

from claude_sessions.approvals.approver import ApprovalRequest
from claude_sessions.config import DEFAULT_APPROVAL_TIMEOUT_S

logger = logging.getLogger(__name__)

APPROVAL_ID_PREFIX = "a-"
APPROVAL_ID_HEX_CHARS = 8
CONSOLE_ROUTE = "console"
DIALOG_ROUTE = "dialog"
# How a wait ended, in approval_resolved events.
ANSWERED = "answered"
TIMED_OUT = "timed_out"
CANCELLED = "cancelled"

# EventBus.publish(agent_id, turn_id, kind, payload); passed in, so approvals never imports
# the daemon package (which imports approvals).
Publish = Callable[[str, str | None, str, dict[str, Any]], object]


class ConsoleApprover:
    """Pending approvals by id, each answered by the approve op or denied at its timeout."""

    def __init__(self, publish: Publish, timeout_s: float = DEFAULT_APPROVAL_TIMEOUT_S) -> None:
        """Configure the approver.

        Args:
            publish: The event bus's publish.
            timeout_s: Seconds a call waits for an answer before it is denied.
        """
        self._publish = publish
        self._timeout_s = timeout_s
        self._pending: dict[str, asyncio.Future[bool]] = {}
        # Each pending call's asking session.
        self._askers: dict[str, str] = {}

    async def approve(self, request: ApprovalRequest) -> bool:
        """Ask with a console card. Matches the Approver protocol.

        Args:
            request: The call to decide.

        Returns:
            The answer, or False on timeout.
        """
        return await self.wait(request, CONSOLE_ROUTE)

    async def wait(self, request: ApprovalRequest, route: str) -> bool:
        """Publish the call as an approval event and wait for its answer.

        Args:
            request: The call to decide.
            route: Where the owner is asked ("console" or "dialog"), shown in the event.

        Returns:
            The answer, or False on timeout. Cancelling the wait (the dialog
            answered first, or the session stopped) publishes it as cancelled.
        """
        approval_id = f"{APPROVAL_ID_PREFIX}{uuid.uuid4().hex[:APPROVAL_ID_HEX_CHARS]}"
        answer = asyncio.get_running_loop().create_future()
        self._pending[approval_id] = answer
        self._askers[approval_id] = request.session_id
        outcome, is_allowed = CANCELLED, False
        try:
            # Inside the try, so a failed publish still drops the pending entry.
            self._emit(request, "approval", _approval_fields(approval_id, request, route))
            async with asyncio.timeout(self._timeout_s):
                is_allowed = await answer
            outcome = ANSWERED
        except TimeoutError:
            outcome = TIMED_OUT
            logger.warning("Approval %s for %s timed out; denying", approval_id, request.tool_name)
        finally:
            del self._pending[approval_id]
            del self._askers[approval_id]
            resolved = {"id": approval_id, "allow": is_allowed, "outcome": outcome}
            self._emit(request, "approval_resolved", resolved)
        return is_allowed

    def agent_of(self, approval_id: str) -> str | None:
        """The session whose call is waiting under this id, or None."""
        return self._askers.get(approval_id)

    def answer(self, approval_id: str, is_allowed: bool) -> bool:
        """Answer a waiting call.

        Args:
            approval_id: The id from its approval event.
            is_allowed: True for Allow.

        Returns:
            True if the call was waiting; False if the id is unknown or already
            answered, timed out or cancelled (a stale card).
        """
        answer = self._pending.get(approval_id)
        if answer is None or answer.done():
            return False
        answer.set_result(is_allowed)
        return True

    def _emit(self, request: ApprovalRequest, kind: str, payload: dict[str, Any]) -> None:
        """Publish one event for the asking session.

        TODO: the gate can't see the session's turn id (it lives in
        managed.py's AgentPublisher), so approval events carry turn_id None
        until the session passes it into the ApprovalRequest.
        """
        self._publish(request.session_id, None, kind, payload)


def _approval_fields(approval_id: str, request: ApprovalRequest, route: str) -> dict[str, Any]:
    """An approval event's fields: what a card shows."""
    return {
        "id": approval_id,
        "route": route,
        "repo": request.repo_name,
        "tool": request.tool_name,
        "description": request.description,
        "is_whole": request.is_whole,
    }

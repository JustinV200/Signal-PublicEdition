"""The Approver interface: how a managed session asks the owner whether a tool call may run.

The daemon builds an ApprovalRequest for each tool call the CLI would prompt
for and awaits an Approver. The real one is DialogApprover (the topmost
signal_confirm Allow/Deny dialog); tests pass a fake. Approvers must always return eventually
(they own their timeout) and should deny when in doubt. An approver that is
also an AutoAllower (the ApprovalRouter) is checked first, so full auto skips asking.
CallRefusedError is its third answer: refused at once, with the reason for the agent.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


def _nothing() -> None:
    """Default on_shown: no one to tell."""


@dataclass(frozen=True)
class ApprovalRequest:
    """One tool call waiting for the owner's yes or no.

    Attributes:
        session_id: The managed session asking.
        repo_name: The repo the session runs in, e.g. "webshop".
        tool_name: The tool, e.g. "Bash".
        description: A short human description of the call (see describe_tool_call).
        on_shown: Called once, just as the owner is actually asked (not while the
            request waits behind another dialog); the session posts its voice note here.
        is_whole: The description shows the call whole (see is_shown_whole). False unless the
            builder says so, so a shell offers Open rather than Allow.
        room_full_auto: The session is a room agent or room request whose stored policy has
            room full auto on: allowed without asking, whatever the local switch says.
        is_room: The session serves a room. The local full-auto switch never answers for it.
        is_outside_room: The session serves a room whose limits don't allow this name. The CLI
            also asks about things that are no tool call (SandboxNetworkAccess, a host a
            command wants to reach), which no hook sees; full auto never approves those.
    """

    session_id: str
    repo_name: str
    tool_name: str
    description: str
    on_shown: Callable[[], None] = field(default=_nothing, compare=False, repr=False)
    room_full_auto: bool = False
    is_outside_room: bool = False
    is_room: bool = False
    is_whole: bool = False


class CallRefusedError(Exception):
    """A call refused without asking the owner; its text tells the agent why."""


@runtime_checkable
class CallRecorder(Protocol):
    """An approver that records the calls a room's full auto allows (ApprovalRouter)."""

    def record_call(self, request: ApprovalRequest) -> None:
        """Record the call before it runs.

        Raises:
            Exception: It couldn't be recorded, so it mustn't run.
        """
        ...


class Approver(Protocol):
    """Decides tool calls for managed sessions."""

    async def approve(self, request: ApprovalRequest) -> bool:
        """Ask whether the call may run.

        Args:
            request: The call to decide.

        Returns:
            True to allow it, False to deny it (including on timeout).
        """
        ...


@runtime_checkable
class AutoAllower(Protocol):
    """An approver that may allow a call without asking (local full auto, ApprovalRouter)."""

    def auto_allow(self, request: ApprovalRequest) -> bool:
        """Return True to allow the call at once (and log it), or False to ask as usual.

        Raises:
            CallRefusedError: It may neither run nor be put to the owner.
        """
        ...

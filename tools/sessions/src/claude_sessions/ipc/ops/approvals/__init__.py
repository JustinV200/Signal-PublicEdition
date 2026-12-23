"""The approvals op group: answer an approval, set local full auto, report console viewers.

require_approvals is the group's one helper; it lives here because every
module beside it is discovered as an op.
"""

from typing import TYPE_CHECKING

from claude_sessions.ipc.ops.spec import OpContext

if TYPE_CHECKING:
    from claude_sessions.approvals import ApprovalRouter


def require_approvals(ctx: OpContext) -> "ApprovalRouter":
    """The daemon's ApprovalRouter.

    Raises:
        RuntimeError: This daemon was built without one (only test harnesses are).
    """
    if ctx.approvals is None:
        raise RuntimeError("approval routing isn't wired into this daemon")
    return ctx.approvals

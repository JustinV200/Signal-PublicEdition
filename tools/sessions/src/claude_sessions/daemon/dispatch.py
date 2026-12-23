"""dispatch: runs one validated IPC request by handing it to its op's handler.

The protocol (ipc.protocol) has already checked op names, argument names,
types, sizes and each argument's own rules against the op registry, so this
only looks the op up and runs it. The registry is loaded when this module is
imported, which happens as the daemon starts, so a broken op module stops the
daemon then rather than failing a request later. A reply to a request that names a
sender has marked agents' text withheld (daemon.room_text), and private agents
cut to almost nothing; such a request can't change one (daemon.private).
"""

from collections.abc import Callable
from typing import Any

from claude_sessions.approvals import ApprovalRouter
from claude_sessions.daemon.manager import SessionManager
from claude_sessions.daemon.private.hide import refuse_from_agent
from claude_sessions.daemon.room_text import withhold
from claude_sessions.ipc import OpContext, Request, op_registry

# Raises OpRegistryError at daemon start if an op module has no OP or a name is taken twice.
OPS = op_registry()


async def dispatch(
    manager: SessionManager,
    request: Request,
    on_shutdown: Callable[[], None],
    approvals: ApprovalRouter | None = None,
) -> Any:
    """Run one request.

    Args:
        manager: The daemon's sessions.
        request: A request that passed ipc.parse_request.
        on_shutdown: Called for the shutdown op, after which the daemon exits.
        approvals: The approval routing the approvals ops act on, if wired.

    Returns:
        JSON-ready result data.

    Raises:
        SessionError, PermissionModeError: The manager refused the operation.
    """
    context = OpContext(manager, on_shutdown, approvals)
    refuse_from_agent(context, request.op, request.args)
    sender = request.args.get("sender")
    result = await OPS[request.op].handler(context, request.args)
    if sender is None:  # The console, which sees everything.
        return result
    # Here, in one place, so no handler can forget it.
    sessions = manager.by_id()
    return withhold(sessions, sender, result)

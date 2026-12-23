"""WaitTools: wait_for and cancel_wait, how main and managers wait on something (spec 7.18, D14).

The waiting agent's id comes from the environment the daemon gave its CLI (roles.env),
never from the model, so an agent can only make waits for itself. Main may cancel any
wait; a manager's cancel names it, so the daemon refuses another agent's.
"""

import os
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from claude_sessions.mcp.tools.common import DaemonCall, call_json
from claude_sessions.roles import AGENT_ID_ENV, is_main_env

NOT_AN_AGENT = "This session isn't a managed agent, so it has no waits."


class WaitTools:
    """Backs wait_for and cancel_wait. Parameters are named as the tools' schemas show them."""

    def __init__(self, call_daemon: DaemonCall) -> None:
        """Args: call_daemon: Sends one request to the (running) daemon; tests pass a fake."""
        self._call_daemon = call_daemon

    async def wait_for(
        self, what: str, in_minutes: int = 0, trigger: dict[str, Any] | None = None
    ) -> str:
        """See descriptions.wait_tools.WAIT_FOR.

        Raises:
            ToolError: This isn't an agent's MCP server, or the daemon refused (the
                scheduler is off, a bad trigger, not exactly one of in_minutes and trigger).
        """
        args: dict[str, Any] = {"agent": _own_id(), "what": what}
        if in_minutes:
            args["in_minutes"] = in_minutes
        if trigger is not None:
            args["trigger"] = trigger
        return await call_json(self._call_daemon, "add_wait", args)

    async def cancel_wait(self, wait_id: str) -> str:
        """See descriptions.wait_tools.CANCEL_WAIT.

        Raises:
            ToolError: This isn't an agent's MCP server, the wait isn't the caller's
                (unless it's main), or the daemon refused.
        """
        args = {"id": wait_id.strip()}
        if not is_main_env(os.environ):
            args["agent"] = _own_id()
        return await call_json(self._call_daemon, "cancel_wait", args)


def _own_id() -> str:
    """The calling agent's id, from SIGNAL_AGENT_ID.

    Raises:
        ToolError: It isn't set (not a session the daemon runs).
    """
    own_id = os.environ.get(AGENT_ID_ENV, "")
    if not own_id:
        raise ToolError(NOT_AN_AGENT)
    return own_id

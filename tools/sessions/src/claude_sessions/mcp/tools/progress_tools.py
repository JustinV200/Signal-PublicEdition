"""ProgressTools: report_progress, how a manager shows its percent done and next step (spec 9).

An agent reports for itself: its id comes from the environment the daemon gave
its CLI (roles.env), not from the model. Main may name a manager instead.
"""

import os

from mcp.server.mcpserver.exceptions import ToolError

from claude_sessions.mcp.tools.common import DaemonCall, call_json
from claude_sessions.roles import AGENT_ID_ENV, is_main_env


class ProgressTools:
    """Backs report_progress. Tool parameters are named as the tool's schema shows them."""

    def __init__(self, call_daemon: DaemonCall) -> None:
        """Args: call_daemon: Sends one request to the (running) daemon; tests pass a fake."""
        self._call_daemon = call_daemon

    # `id` shadows the builtin, but it is the argument name the tool schema promises.
    async def report_progress(
        self,
        pct: int,
        next: str = "",  # noqa: A002
        id: str = "",  # noqa: A002
        needs_owner: bool = False,
    ) -> str:
        """See descriptions.progress_tools.REPORT_PROGRESS.

        Raises:
            ToolError: This isn't an agent's MCP server, a non-main agent named another
                agent, or the daemon refused.
        """
        own_id = os.environ.get(AGENT_ID_ENV, "")
        target = id.strip()
        if target and not is_main_env(os.environ):
            raise ToolError("Only main may report progress for another agent; leave id empty.")
        target = target or own_id
        if not target:
            raise ToolError("This session isn't a managed agent, so it has no progress to report.")
        args = {"id": target, "pct": pct, "next": next.strip()}
        if needs_owner:
            args["needs_owner"] = True
        return await call_json(self._call_daemon, "report_progress", args)

"""ApprovalTools: main relays the owner's Allow/Deny from the chat to a waiting tool call (7.4).

A prompt-injection target: the guards (main only, a short owner quote, a
warning log of every call) are owner_answer.relay_owner_answer's, shared with
answer_question. It also needs the exact approval id, and full auto is not
exposed as a tool at all.
"""

from claude_sessions.mcp.tools.common import DaemonCall
from claude_sessions.mcp.tools.owner_answer import relay_owner_answer


class ApprovalTools:
    """Backs answer_approval. Tool parameters are named as the tool's schema shows them."""

    def __init__(self, call_daemon: DaemonCall) -> None:
        """Args: call_daemon: Sends one request to the (running) daemon; tests pass a fake."""
        self._call_daemon = call_daemon

    async def answer_approval(self, approval_id: str, allow: bool, user_said: str) -> str:
        """See descriptions.approval_tools.ANSWER_APPROVAL.

        Raises:
            ToolError: This isn't main's MCP server, user_said is blank or too long,
                or the daemon refused.
        """
        args = {"id": approval_id, "allow": allow}
        return await relay_owner_answer(self._call_daemon, "approve", args, user_said)

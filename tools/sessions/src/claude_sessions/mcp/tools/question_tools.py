"""QuestionTools: main relays the owner's text or voice answer to a manager's question (D8).

A prompt-injection target like answer_approval, with the same guards
(owner_answer.relay_owner_answer: main only, a short owner quote, a warning
log of every call). It needs the exact question id from the relay note.
"""

from typing import Any

from claude_sessions.mcp.tools.common import DaemonCall
from claude_sessions.mcp.tools.owner_answer import relay_owner_answer


class QuestionTools:
    """Backs answer_question. Tool parameters are named as the tool's schema shows them."""

    def __init__(self, call_daemon: DaemonCall) -> None:
        """Args: call_daemon: Sends one request to the (running) daemon; tests pass a fake."""
        self._call_daemon = call_daemon

    async def answer_question(
        self,
        question_id: str,
        user_said: str,
        answers: dict[str, str] | None = None,
        skipped: bool = False,
    ) -> str:
        """See descriptions.question_tools.ANSWER_QUESTION.

        Raises:
            ToolError: This isn't main's MCP server, user_said is blank or too long, or
                the daemon refused (it needs exactly one of answers and skipped).
        """
        args: dict[str, Any] = {"id": question_id}
        if answers is not None:
            args["answers"] = answers
        if skipped:
            args["skipped"] = True
        return await relay_owner_answer(self._call_daemon, "answer_question", args, user_said)

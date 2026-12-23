"""QuestionRouter: picks where an agent's question is asked (spec 7.5a, plan D8).

Routed like an approval (approvals.ApprovalRouter), with two differences:
full auto never answers a question, and nothing defaults to "no": a skip and
the timeout both let the agent carry on with its own default.
- Fresh viewer presence (a console page is open): the question waits as a
  `question` event for the console's answer.
- Otherwise: the desktop choose dialog, while the same question also waits
  as an event, so main can relay an answer from a text or voice reply. The
  first answer wins and closes the other.
"""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass

from claude_sessions.approvals import ViewerPresence
from claude_sessions.daemon.questions.dialog import DialogAsker
from claude_sessions.daemon.questions.pending import (
    Answers,
    PendingQuestions,
    QuestionError,
    QuestionRequest,
)

CONSOLE_ROUTE = "console"
DIALOG_ROUTE = "dialog"


@dataclass(frozen=True)
class QuestionRouter:
    """The daemon's question routing; the answer_question op calls answer().

    Attributes:
        pending: Questions waiting as events, and their answers.
        dialog: The desktop dialog, used when no console page is open.
        presence: Whether a console page is open (shared with the approvals).
    """

    pending: PendingQuestions
    dialog: DialogAsker
    presence: ViewerPresence

    async def ask(self, request: QuestionRequest) -> Answers:
        """Ask the owner where they are looking and wait for the answer.

        Args:
            request: The ask.

        Returns:
            The answers keyed by question text, or None when skipped or timed out.
        """
        if self.presence.is_fresh:
            return await self.pending.wait(self.pending.open(request, CONSOLE_ROUTE))
        question_id = self.pending.open(request, DIALOG_ROUTE)
        dialog = asyncio.create_task(self._answer_from_dialog(question_id, request))
        try:
            return await self.pending.wait(question_id)
        finally:
            # Cancelling the dialog closes it (signal_confirm kills its child process).
            dialog.cancel()
            await asyncio.gather(dialog, return_exceptions=True)

    def answer(self, question_id: str, answers: Mapping[str, str] | None, is_skipped: bool) -> bool:
        """Answer or skip a waiting question (the answer_question op).

        Args:
            question_id: The id from its question event.
            answers: Answers keyed by question text or 1-based number, or None when skipping.
            is_skipped: True to skip it.

        Returns:
            True if the question was waiting; False for one that already ended.

        Raises:
            QuestionError: Not exactly one of answers and is_skipped was given, or the
                answers don't fit the question (see PendingQuestions.answer).
        """
        if is_skipped == (answers is not None):
            raise QuestionError("send either answers or skipped: true, not both or neither")
        return self.pending.answer(question_id, answers)

    def agent_of(self, question_id: str) -> str | None:
        """Who asked a waiting question, or None for one that isn't waiting."""
        return self.pending.agent_of(question_id)

    async def _answer_from_dialog(self, question_id: str, request: QuestionRequest) -> None:
        """Show the dialog and pass its answer (or skip) on, unless another answer came first."""
        answers = await self.dialog.ask(request, self.pending.timeout_s)
        self.pending.answer(question_id, answers)

"""DialogAsker: asks an agent's questions in the desktop choose dialog (packages/confirm).

Used when no console page is open (plan D8). The questions of one ask are
shown one dialog at a time, and asks from several agents wait their turn
rather than stacking windows. Each dialog lists the options (the
recommended one labelled in text) and an Other field. Closing a dialog skips
that question; skipping every question skips the ask. The dialog runs in its
own child process, so the daemon keeps serving meanwhile.

A multi-select question still takes one pick here (or a typed list in Other);
the console's dialog offers several.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from signal_confirm import choose_async

from claude_sessions.agents import Question
from claude_sessions.daemon.questions.pending import ROOM_NOTE, Answers, QuestionRequest

logger = logging.getLogger(__name__)

TITLE_PREFIX = "Question from"
# A question with less time left than this is skipped instead of flashing a dialog.
MIN_DIALOG_S = 1.0

# (title, question, options, *, recommended, allow_other, timeout_s) -> the pick or None.
# The real one is signal_confirm.choose_async.
ShowChoose = Callable[..., Awaitable[str | None]]


class DialogAsker:
    """Shows each question of an ask in turn and collects the answers."""

    def __init__(self, show_choose: ShowChoose = choose_async) -> None:
        """Configure the asker.

        Args:
            show_choose: Shows one choose dialog and awaits the pick; tests pass a fake.
        """
        self._show_choose = show_choose
        self._dialog_lock = asyncio.Lock()

    async def ask(self, request: QuestionRequest, timeout_s: float) -> Answers:
        """Ask every question of one request.

        Args:
            request: The ask.
            timeout_s: Seconds for the whole ask, queue included; the caller also
                stops waiting then, which closes any dialog still open.

        Returns:
            The answered questions keyed by text, or None if none were answered.
            A dialog that fails to show skips its question.
        """
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout_s
        answers: dict[str, str] = {}
        async with self._dialog_lock:
            for question in request.questions:
                remaining_s = deadline - loop.time()
                if remaining_s < MIN_DIALOG_S:
                    break
                pick = await self._show(request, question, remaining_s)
                if pick is not None:
                    answers[question.text] = pick
        return answers or None

    async def _show(
        self, request: QuestionRequest, question: Question, timeout_s: float
    ) -> str | None:
        """One dialog for one question; None when skipped or it couldn't be shown."""
        title = f"{TITLE_PREFIX} {request.asker_name} ({request.repo_name})"
        body = _question_text(question)
        if request.room is not None:  # the title is the member's id alone, the note is first
            title = f"{TITLE_PREFIX} {request.asker_name}"
            body = f"{ROOM_NOTE}\n{body}"
        try:
            return await self._show_choose(
                title,
                body,
                [option.label for option in question.options],
                recommended=question.recommended,
                allow_other=True,
                timeout_s=timeout_s,
            )
        except Exception:
            logger.exception("Couldn't show the question dialog; skipping the question")
            return None


def _question_text(question: Question) -> str:
    """The dialog body: the header, the question, then each option's description."""
    lines = [question.header, question.text] if question.header else [question.text]
    descriptions = [
        f"{option.label}: {option.description}" for option in question.options if option.description
    ]
    if descriptions:
        lines += ["", *descriptions]
    return "\n".join(lines)

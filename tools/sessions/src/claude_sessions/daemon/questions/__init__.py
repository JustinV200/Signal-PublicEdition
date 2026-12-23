"""Public API of daemon.questions: agents' questions to the owner, routed like approvals (D8).

A session's approval gate hands each ask to the QuestionRouter: a console
dialog while a page is open, else the desktop choose dialog, with main able
to answer either way through the answer_question op. Full auto never answers.
"""

from claude_sessions.daemon.questions.dialog import DialogAsker
from claude_sessions.daemon.questions.pending import (
    QUESTION_ID_PREFIX,
    ROOM_NOTE,
    Answers,
    PendingQuestions,
    QuestionError,
    QuestionRequest,
    RoomTag,
)
from claude_sessions.daemon.questions.router import CONSOLE_ROUTE, DIALOG_ROUTE, QuestionRouter

__all__ = [
    "CONSOLE_ROUTE",
    "DIALOG_ROUTE",
    "QUESTION_ID_PREFIX",
    "Answers",
    "DialogAsker",
    "PendingQuestions",
    "QuestionError",
    "QuestionRequest",
    "QuestionRouter",
    "ROOM_NOTE",
    "RoomTag",
]

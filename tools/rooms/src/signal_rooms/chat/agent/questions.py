"""The shape of a room agent's questions and of their answers. Peer fields are untrusted.

Part of chat/agent/. A question item carries what the runner's sessions tool said its agent
asks, so the same rules check both (sessions_cli.py) and a peer's item. The sizes are those of
the dialog that shows them (signal_confirm).
"""

import re

from signal_rooms.chat.text import text_problem

QUESTION_ID = re.compile(r"q-[0-9a-f]{8}")
MAX_QUESTIONS = 4
MIN_OPTIONS, MAX_OPTIONS = 2, 10
QUESTION_CHARS, HEADER_CHARS, OPTION_CHARS, ANSWER_CHARS = 2000, 100, 120, 500
_QUESTION_KEYS = frozenset({"question", "header", "options", "multi", "recommended"})


def is_line(value: object, limit: int) -> bool:
    """Whether `value` is readable text of at most `limit` characters."""
    return text_problem(value, 4 * limit) is None and len(value) <= limit


def _is_question(q: object) -> bool:
    if not isinstance(q, dict) or set(q) != _QUESTION_KEYS:
        return False
    header, options, recommended = q["header"], q["options"], q["recommended"]
    return (
        is_line(q["question"], QUESTION_CHARS)
        and (header == "" or is_line(header, HEADER_CHARS))
        and isinstance(options, list)
        and MIN_OPTIONS <= len(options) <= MAX_OPTIONS
        and all(is_line(option, OPTION_CHARS) for option in options)
        and isinstance(q["multi"], bool)
        and (recommended is None or (type(recommended) is int and 0 <= recommended < len(options)))
    )


def is_asked(q: object, questions: object) -> bool:
    """Whether `q` is a question id and `questions` 1 to MAX_QUESTIONS well-formed questions."""
    return (
        isinstance(q, str)
        and QUESTION_ID.fullmatch(q) is not None
        and isinstance(questions, list)
        and 1 <= len(questions) <= MAX_QUESTIONS
        and all(_is_question(entry) for entry in questions)
    )


def is_answers(answers: object) -> bool:
    """Whether `answers` is None (skipped) or short texts keyed by question number."""
    numbers = {str(n) for n in range(1, MAX_QUESTIONS + 1)}
    return answers is None or (
        isinstance(answers, dict)
        and bool(answers)
        and set(answers) <= numbers
        and all(is_line(answer, ANSWER_CHARS) for answer in answers.values())
    )

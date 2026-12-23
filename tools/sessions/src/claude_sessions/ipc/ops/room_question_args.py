"""The arguments of `room_run_answer` and `room_run_question`, and their value rules.

A helper module beside the groups, so the registry doesn't take it for an op. The limits are
those of a question item (rooms' chat/agent/fields.py); the daemon cleans the text itself.
"""

import re
from typing import Any

from claude_sessions.ipc.ops.room_args import MEMBER_ID_PATTERN
from claude_sessions.ipc.ops.spec import ArgSpec
from claude_sessions.ipc.protocol import ProtocolError

# daemon.questions' ids.
QUESTION_ID_PATTERN = re.compile(r"q-[0-9a-f]{8}")
MAX_QUESTIONS = 4
MIN_OPTIONS, MAX_OPTIONS = 2, 10
QUESTION_CHARS, HEADER_CHARS, OPTION_CHARS, ANSWER_CHARS = 2000, 100, 120, 500
NAME_CHARS = 200
_QUESTION_KEYS = {"question", "header", "options", "multi", "recommended"}


def check_question_id(value: str) -> None:
    """Refuse anything that isn't a question id."""
    if not QUESTION_ID_PATTERN.fullmatch(value):
        raise ProtocolError("that isn't a question id")


def check_hash(value: str) -> None:
    """Refuse an item hash or key that isn't 64 lowercase hex characters."""
    if not MEMBER_ID_PATTERN.fullmatch(value):
        raise ProtocolError("a key is 64 lowercase hex characters")


def check_answers(value: Any) -> None:
    """Refuse answers that aren't question numbers with short texts."""
    numbers = {str(n) for n in range(1, MAX_QUESTIONS + 1)}
    if not value or not set(value) <= numbers:
        raise ProtocolError("answers are keyed by question number")
    if not all(_is_text(answer, ANSWER_CHARS) for answer in value.values()):
        raise ProtocolError(f"an answer is 1 to {ANSWER_CHARS} characters")


def check_questions(value: Any) -> None:
    """Refuse anything but 1 to MAX_QUESTIONS well-formed questions."""
    if not 1 <= len(value) <= MAX_QUESTIONS or not all(_is_question(q) for q in value):
        raise ProtocolError("questions aren't in the question shape")


def _is_text(value: Any, limit: int) -> bool:
    return isinstance(value, str) and len(value.strip()) > 0 and len(value) <= limit


def _is_question(q: Any) -> bool:
    if not isinstance(q, dict) or set(q) != _QUESTION_KEYS:
        return False
    options, recommended = q["options"], q["recommended"]
    header = q["header"]
    return (
        _is_text(q["question"], QUESTION_CHARS)
        and isinstance(header, str)
        and len(header) <= HEADER_CHARS
        and isinstance(options, list)
        and MIN_OPTIONS <= len(options) <= MAX_OPTIONS
        and all(_is_text(option, OPTION_CHARS) for option in options)
        and isinstance(q["multi"], bool)
        and (recommended is None or (type(recommended) is int and 0 <= recommended < len(options)))
    )


QUESTION = ArgSpec("question", str, max_chars=10, check=check_question_id)
ANSWERS = ArgSpec("answers", dict, is_required=False, check=check_answers)
KEY = ArgSpec("key", str, max_chars=64, check=check_hash)
ASK = ArgSpec("ask", str, max_chars=64, check=check_hash)
ASKER_KEY = ArgSpec("asker_key", str, max_chars=64, check=check_hash)
ASKER_ID = ArgSpec("asker_id", str, max_chars=NAME_CHARS)
ROOM_NAME = ArgSpec("room_name", str, max_chars=NAME_CHARS)
QUESTIONS = ArgSpec("questions", list, check=check_questions)

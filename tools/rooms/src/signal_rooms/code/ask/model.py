"""The constants, types and fixed error words of "ask their agent".

Part of code/ask. Only the fixed words below ever reach the asker as an error: exception text can
hold local paths, so it stays in this machine's log.
"""

from dataclasses import asdict, dataclass
from typing import Any

ASK_MODE = "secure"
START_METHOD = "ask_start"
RESULT_METHOD = "ask_result"
ASK_ID_CHARS = 32
REPO_ID_CHARS = 16
MAX_QUESTION_CHARS = 8000
MAX_ANSWER_BYTES = 49_152
# A raw answer over this is refused before any processing.
MAX_RAW_ANSWER_CHARS = 4 * MAX_ANSWER_BYTES
MAX_ERROR_CHARS = 200

QUEUED, WORKING, DONE, FAILED, UNKNOWN = "queued", "working", "done", "failed", "unknown"
STATES = (QUEUED, WORKING, DONE, FAILED, UNKNOWN)

NO_REPO = "no shared repo here"
NAME_REPO = "name the repo"
BRANCH_NOT_SHARED = "the branch isn't shared"
TOO_MANY = "too many questions, try again later"
TOO_LARGE = "the code is too large to share"
NO_ANSWER = "their agent couldn't answer"
TIMED_OUT = "it took too long"
SHARING_OFF = "sharing is off for you now"

# Opens an answer made without some files. It names and counts none of them.
SOME_LEFT_OUT = "Some files aren't shared."


class AskError(RuntimeError):
    """An ask step failed. The message may hold local detail: log it, don't send it."""


class Refused(AskError):
    """A failure whose message is one of the fixed words above, so the asker may see it."""


@dataclass(frozen=True)
class Ask:
    """One question as received: `sender` is the key the link proved, never a claim."""

    room: str
    sender: str
    ask: str
    question: str
    repo: str | None
    asked_at: int


@dataclass(frozen=True)
class Outcome:
    """Where one ask is, and its answer or error."""

    state: str
    text: str = ""
    error: str | None = None
    truncated: bool = False

    def to_json(self) -> dict[str, Any]:
        """The `ask_result` reply."""
        return asdict(self)


def question_problem(value: object) -> str | None:
    """None for a usable question, else what is wrong with it in words."""
    if not isinstance(value, str) or not 1 <= len(value) <= MAX_QUESTION_CHARS:
        return f"a question is 1 to {MAX_QUESTION_CHARS} characters"
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:  # a lone surrogate can't go on the wire
        return "the question has characters that can't be sent"
    return None

"""The job hunt page's needs-info questions, read and answered only through `jobhunt questions`.

`tools/jobhunt` is the one writer of questions.jsonl and profile.md's "Application answers"
(plan decision 2), so this module never touches those files. Answers are untrusted text: each
call is checked and capped here before any command runs, and goes as an argv list (never a
shell string) in the `--flag=value` form, so a value starting with `-` is never read as a flag.
Exit 1 is a refusal (`SettingsRefused`, the route answers 400); exit 3 is a conflict with an
existing profile.md line (`AnswerConflict`, 409); any other failure is a ToolReadError (502).
"""

import json
import re
from typing import Any

from signal_brief import MAX_LONG_ANSWER_CHARS

from signal_console.paths import REPO_ROOT
from signal_console.server.tool_pages.desk.jobhunt.settings_cli import reply_object, run_jobhunt
from signal_console.server.tool_pages.frame import CliResult, ToolReadError

QUESTION_ID = re.compile(r"q-[0-9a-f]{10}")
MAX_VALUE_CHARS = MAX_LONG_ANSWER_CHARS  # the longest answer any ask kind takes
MAX_URL_CHARS = 500
CONFLICT_EXIT = 3
URL_BAD_CHARS = re.compile(r"[\x00-\x20\x7f]")  # whitespace and control characters


class AnswerConflict(ToolReadError):
    """profile.md already has a different answer to this question (the route answers 409).

    Attributes:
        qid: The question id.
        old: The line profile.md has now.
        new: The line the answer would write.
    """

    def __init__(self, qid: str, old: str, new: str) -> None:
        super().__init__("profile.md already has a different answer to that question")
        self.qid, self.old, self.new = qid, old, new


def _checked_id(qid: Any) -> str:
    if not isinstance(qid, str) or not QUESTION_ID.fullmatch(qid):
        raise ValueError("that isn't a question id")
    return qid


def _checked_value(value: Any) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= MAX_VALUE_CHARS or "\x00" in value:
        raise ValueError(f"an answer is 1 to {MAX_VALUE_CHARS} characters of text")
    return value


def _checked_url(url: Any) -> str:
    ok = isinstance(url, str) and 0 < len(url) <= MAX_URL_CHARS and not URL_BAD_CHARS.search(url)
    if not ok or not url.startswith(("https://", "http://")):
        raise ValueError("that isn't an application's web address")
    return url


def _conflict(qid: str, result: CliResult) -> AnswerConflict:
    """The conflict the CLI printed on stdout, else a ToolReadError-grade failure."""
    try:
        found = json.loads(result.stdout)["conflict"]
        old, new = found["old"], found["new"]
    except (ValueError, KeyError, TypeError) as error:
        raise ToolReadError("jobhunt printed a conflict the console can't read") from error
    if not (isinstance(old, str) and isinstance(new, str)):
        raise ToolReadError("jobhunt printed a conflict the console can't read")
    return AnswerConflict(qid, old, new)


async def read_questions() -> dict:
    """`jobhunt questions list --json`: the open questions and who asked them.

    Raises:
        ToolReadError: The CLI failed or printed something that isn't a JSON object.
    """
    return reply_object(await run_jobhunt(REPO_ROOT, "questions", "list", "--json"))


async def answer_question(qid: str, value: str, replace: bool, from_home: bool = False) -> dict:
    """Save an answer to profile.md; the view JSON plus `result` and `warnings`.

    Args:
        qid: The question id (`q-` and 10 hex digits).
        value: The answer, 1 to 1000 characters.
        replace: Swap a different line profile.md already has for this question.
        from_home: The answer came from a Home wait; jobhunt saves it only if that wait
            is its own (`--from-home`). The Job hunt page leaves this False.

    Raises:
        ValueError: The id, value or flag is wrong (no CLI call is made).
        SettingsRefused: The CLI refused the answer (it doesn't fit the question's kind).
        AnswerConflict: profile.md has a different answer and `replace` is False.
    """
    qid, value = _checked_id(qid), _checked_value(value)
    if not isinstance(replace, bool):
        raise ValueError("replace must be true or false")
    if not isinstance(from_home, bool):
        raise ValueError("from_home must be true or false")
    args = ["questions", "answer", f"--id={qid}", f"--value={value}"]
    args += ["--replace"] if replace else []
    args += ["--from-home"] if from_home else []
    result = await run_jobhunt(REPO_ROOT, *args)
    if result.code == CONFLICT_EXIT:
        raise _conflict(qid, result)
    return reply_object(result)


async def skip_application(url: str) -> dict:
    """Skip one application's questions; the view JSON plus `result` and `warnings`.

    Raises:
        ValueError: The address is wrong (no CLI call is made).
        SettingsRefused: The CLI refused it (no question was registered for that application).
    """
    return reply_object(
        await run_jobhunt(REPO_ROOT, "questions", "skip", f"--url={_checked_url(url)}")
    )

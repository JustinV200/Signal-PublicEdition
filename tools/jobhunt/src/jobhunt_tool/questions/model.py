"""The questions subpackage's data shapes, limits and errors."""

import re
from dataclasses import dataclass
from pathlib import Path

from signal_brief import BriefPaths

KINDS = ("yes_no", "choice", "text", "long_text", "date")
MAX_QUESTION_CHARS = 300
MAX_NAME_CHARS = 120  # company, title
MAX_URL_CHARS = 500
MAX_FORM_OPTIONS, MAX_FORM_OPTION_CHARS = 20, 80  # kept for display
MAX_QUESTIONS_PER_ADD = 10
MAX_ADD_FILE_BYTES = 64 * 1024
ID_PATTERN = re.compile(r"^q-[0-9a-f]{10}$")


class QuestionsError(ValueError):
    """A questions command was refused; the words say why."""


class AnswerConflict(QuestionsError):
    """profile.md already holds a different answer to the question (never overwritten silently)."""

    def __init__(self, qid: str, old: str, new: str):
        super().__init__(f"profile.md already has a different answer to {qid}")
        self.qid, self.old, self.new = qid, old, new


@dataclass(frozen=True)
class Asked:
    """One application that asked a question."""

    url: str
    company: str
    title: str
    at: str  # local ISO time the question was registered


@dataclass(frozen=True)
class Question:
    """One distinct question (grouped by id) and the applications that asked it."""

    id: str
    text: str
    kind: str  # one of KINDS
    options: tuple[str, ...]  # choice only (2-6, each <= 40); () otherwise
    form_options: tuple[str, ...]  # what the form listed, for display; set when kind is text
    asked: tuple[Asked, ...]


@dataclass(frozen=True)
class QuestionFiles:
    """Every file the questions code touches. The CLI builds this from `paths` at call time."""

    questions: Path
    applications: Path
    profile: Path
    lock: Path
    brief: BriefPaths

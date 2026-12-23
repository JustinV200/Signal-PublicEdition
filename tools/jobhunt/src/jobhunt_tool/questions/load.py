"""Reads the three files the questions view comes from, once, into one State."""

from dataclasses import dataclass

from signal_brief import BriefPaths

from jobhunt_tool import paths
from jobhunt_tool.questions.model import Question, QuestionFiles
from jobhunt_tool.questions.profile import read_answers
from jobhunt_tool.questions.store import read_events, read_rows
from jobhunt_tool.questions.view import build_view, group_questions


@dataclass(frozen=True)
class State:
    """questions.jsonl, applications.csv and profile.md as read at one moment."""

    adds: list[dict]
    skipped: set[str]
    unreadable: int
    rows: list[dict]
    csv_error: str | None
    answers: dict[str, str]

    @property
    def questions(self) -> dict[str, Question]:
        """Every registered question by id (open or not)."""
        return group_questions(self.adds)

    @property
    def view(self) -> dict:
        """The view dict (see view.build_view)."""
        return build_view(self.adds, self.skipped, self.rows, self.answers)


def default_files() -> QuestionFiles:
    """The owner's real files (read at call time, so tests can redirect the paths)."""
    return QuestionFiles(
        paths.QUESTIONS_PATH,
        paths.APPLICATIONS_PATH,
        paths.PROFILE_PATH,
        paths.QUESTIONS_LOCK,
        BriefPaths(state_dir=paths.BRIEF_STATE_DIR),
    )


def load_state(files: QuestionFiles) -> State:
    """Read the files. A missing file reads as empty; a bad line is counted, never fatal."""
    adds, skipped, unreadable = read_events(files.questions)
    rows, csv_error = read_rows(files.applications)
    text = files.profile.read_bytes().decode("utf-8") if files.profile.exists() else ""
    return State(adds, skipped, unreadable, rows, csv_error, read_answers(text))

"""Keeps one brief wait per open question, so the questions show on Home.

The wait's key is `jobhunt:<question id>`. Sync pulls answers given on Home into
profile.md, logs a wait for each open question and closes waits whose question is no
longer open. It is idempotent: a missed call is fixed by the next one. It takes no lock;
the caller holds the questions lock.
"""

from datetime import datetime

from signal_brief import (
    ANSWERED_REASON,
    AskSpec,
    Entry,
    NewEntry,
    append_entry,
    current_entries,
    resolve_entry,
)

from jobhunt_tool.questions.load import load_state
from jobhunt_tool.questions.model import (
    ID_PATTERN,
    AnswerConflict,
    Question,
    QuestionFiles,
    QuestionsError,
)
from jobhunt_tool.questions.profile import write_answer
from jobhunt_tool.questions.view import open_questions

KEY_PREFIX = "jobhunt:"  # + the question id, e.g. "jobhunt:q-3f9a1c2b7d"
SOURCE = "jobhunt"
TITLE_LEAD = "Job form question: "
MAX_TITLE_CHARS = 140
MAX_DETAIL_CHARS = 600
_SHOWN_APPLICANTS = 2
_CLOSING_LINE = (
    "Answer here or on the Job hunt page; jobhunt saves it to profile.md and retries those "
    "applications on its next run. Skipping one application is on the Job hunt page."
)


def ask_for(question: Question) -> AskSpec:
    """The brief ask for a question: its kind, its options when a choice, and decline."""
    ask: AskSpec = {"type": question.kind, "decline": True}
    if question.kind == "choice":
        ask["options"] = list(question.options)
    return ask


def _title(text: str) -> str:
    room = MAX_TITLE_CHARS - len(TITLE_LEAD) - 2  # the two quotes
    shown = text if len(text) <= room else text[: room - 1] + "…"
    return f'{TITLE_LEAD}"{shown}"'


def _asked_by(question: Question) -> str:
    names = [f"{a.company} ({a.title})" for a in question.asked]
    if len(names) <= _SHOWN_APPLICANTS:
        return "Asked by " + " and ".join(names) + "."
    more = len(names) - _SHOWN_APPLICANTS
    return "Asked by " + ", ".join(names[:_SHOWN_APPLICANTS]) + f" and {more} more."


def wait_for(question: Question) -> NewEntry:
    """The wait that shows `question` on Home (untrusted: its text came from a job site)."""
    lines = [_asked_by(question)]
    if question.kind == "text" and question.form_options:
        lines.append("Form options: " + "; ".join(question.form_options) + ".")
    lines.append(_CLOSING_LINE)
    detail = "\n".join(lines)
    if len(detail) > MAX_DETAIL_CHARS:
        detail = detail[: MAX_DETAIL_CHARS - 1] + "…"
    return NewEntry(
        "waiting",
        _title(question.text),
        key=KEY_PREFIX + question.id,
        detail=detail,
        priority="normal",
        untrusted=True,
        source=SOURCE,
        ask=ask_for(question),
    )


def is_own_wait(entry: Entry, question: Question) -> bool:
    """True when `entry` is the wait jobhunt itself logs for `question`.

    Any session can log a wait under a `jobhunt:q-...` key with another title or ask, and
    the owner's answer to it would then be saved to profile.md as the answer to the real
    question. So the entry must be an untrusted jobhunt wait with the title and ask this
    question gives. The detail is left out: it lists the applicants, which grows between
    syncs, and the title and ask carry what the owner answered (the question and its options).
    """
    content = entry.content
    return (
        content.kind == "waiting"
        and content.source == SOURCE
        and content.untrusted is True
        and content.title == wait_for(question).title
        and content.ask == ask_for(question)
    )


def _question_id(entry: Entry) -> str | None:
    """The question id in a jobhunt wait's key, or None for any other entry."""
    if not entry.key.startswith(KEY_PREFIX):
        return None
    qid = entry.key[len(KEY_PREFIX) :]
    return qid if ID_PATTERN.match(qid) else None


def _pull(files: QuestionFiles, now: datetime, errors: list[str]) -> list[str]:
    """Save answers given on Home that profile.md doesn't have yet. Returns the ids saved."""
    state = load_state(files)
    questions, pulled = state.questions, []
    for entry in current_entries(files.brief):
        qid = _question_id(entry)
        answered = entry.resolved and entry.reason == ANSWERED_REASON and entry.content.answer
        if not (qid and answered and qid in questions and qid not in state.answers):
            continue
        if not is_own_wait(entry, questions[qid]):
            errors.append(
                f"{qid}: the Home item doesn't match the question; answer it on the Job hunt page"
            )
            continue
        try:
            if write_answer(files.profile, questions[qid], entry.content.answer, now.date()):
                pulled.append(qid)
        except AnswerConflict:
            errors.append(
                f"{qid}: profile.md already has a different answer; answer it on the Job hunt page"
            )
        except QuestionsError as err:
            errors.append(f"{qid}: {err}")
    return pulled


def sync_brief(files: QuestionFiles, now: datetime) -> dict:
    """Pull Home's answers into profile.md, log a wait per open question, close the rest.

    Returns:
        {"pulled": [ids], "logged": n, "closed": n, "errors": [words]}

    Raises:
        StateFileError: the brief or its lock couldn't be written (BriefLogError).
        (A wait the brief refuses is reported in `errors`; the other questions still sync.)
    """
    errors: list[str] = []
    pulled = _pull(files, now, errors)
    state = load_state(files)  # after the pull, so answers just saved close their waits
    wanted = open_questions(state.questions, state.skipped, state.rows, state.answers)
    before = {e.key: e for e in current_entries(files.brief)}
    logged = 0
    for question in wanted:
        known = before.get(KEY_PREFIX + question.id)
        answered = known and known.resolved and known.reason == ANSWERED_REASON
        if answered and known.content.answer and is_own_wait(known, question):
            continue  # answered on Home but not saved yet (a failed pull): re-logging would wipe it
        try:
            entry = append_entry(files.brief, wait_for(question), now)
        except ValueError as err:  # one bad question must not stop the others
            errors.append(f"{question.id}: {err}")
            continue
        logged += known is None or known.digest != entry.digest
    open_ids = {q.id for q in wanted}
    closed = 0
    for entry in current_entries(files.brief):
        qid = _question_id(entry)
        if qid and entry.is_open_wait and qid not in open_ids:
            resolve_entry(files.brief, entry.key, now)
            closed += 1
    return {"pulled": pulled, "logged": logged, "closed": closed, "errors": errors}

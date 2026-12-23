"""The three things that change state: register questions, answer one, skip an application.

Each runs under the questions lock, and writes questions.jsonl, profile.md or the brief
(never applications.csv, which the run owns).
"""

import re
from datetime import datetime

from signal_brief import (
    ANSWERED_REASON,
    ERROR_QUOTE_CHARS,
    BriefLogError,
    answer_entry,
    check_answer,
    current_entries,
)
from signal_jsonstate import state_lock

from jobhunt_tool.questions.brief_sync import KEY_PREFIX, ask_for, is_own_wait, sync_brief
from jobhunt_tool.questions.load import load_state
from jobhunt_tool.questions.model import (
    ID_PATTERN,
    KINDS,
    MAX_FORM_OPTION_CHARS,
    MAX_FORM_OPTIONS,
    MAX_NAME_CHARS,
    MAX_QUESTION_CHARS,
    MAX_QUESTIONS_PER_ADD,
    MAX_URL_CHARS,
    Question,
    QuestionFiles,
    QuestionsError,
)
from jobhunt_tool.questions.normalise import clean_text, fits_choice, infer_kind, question_id
from jobhunt_tool.questions.profile import write_answer
from jobhunt_tool.questions.store import append_events

# A form label longer than this is refused; one longer than the display limit is cut.
MAX_FORM_LABEL_READ_CHARS = 1000
_URL = re.compile(r"^https?://\S+$")


def _stamp(now: datetime) -> str:
    """Local ISO time to the second, without an offset (what the files hold)."""
    return now.replace(tzinfo=None).isoformat(timespec="seconds")


def _check_url(value: object) -> str:
    if not (isinstance(value, str) and len(value) <= MAX_URL_CHARS and _URL.match(value)):
        raise QuestionsError("url must be an http(s) address with no spaces")
    return value


def _form_options(raw: object) -> list[str]:
    """The form's option labels, cleaned and cut to the display limits (junk is dropped)."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise QuestionsError("options must be a list")
    labels = [
        clean_text("option", o, MAX_FORM_LABEL_READ_CHARS)[:MAX_FORM_OPTION_CHARS]
        for o in raw
        if isinstance(o, str) and o.strip()
    ]
    return labels[:MAX_FORM_OPTIONS]


def _question_fields(raw: object) -> dict:
    """One batch question as the fields of an add event (text, id, kind, options, form_options)."""
    if not isinstance(raw, dict):
        raise QuestionsError("each question must be an object")
    text = clean_text("question", raw.get("text"), MAX_QUESTION_CHARS)
    form = _form_options(raw.get("options"))
    kind = raw.get("kind") or infer_kind(text, form)
    if kind not in KINDS:
        raise QuestionsError(f"kind must be one of {', '.join(KINDS)}")
    if kind == "choice" and not fits_choice(form):
        kind = "text"  # the form's list doesn't fit a brief choice: keep it for display
    options = form if kind == "choice" else []
    return {
        "id": question_id(text),
        "text": text,
        "kind": kind,
        "options": options,
        "form_options": form if kind == "text" else [],
    }


def add_questions(files: QuestionFiles, batch: dict, now: datetime) -> dict:
    """Register the blocking questions of one application.

    Args:
        files: The files to use.
        batch: {"url", "company", "title", "questions": [{"text", "kind"?, "options"?}]},
            1 to 10 questions.
        now: When it's registered.

    Returns:
        {"added": [ids], "already": [ids]}; a question already registered for the url isn't
        written again.

    Raises:
        QuestionsError: the batch breaks a rule (the words say which).
    """
    if not isinstance(batch, dict):
        raise QuestionsError("the file must hold a JSON object")
    url = _check_url(batch.get("url"))
    company = clean_text("company", batch.get("company"), MAX_NAME_CHARS)
    title = clean_text("title", batch.get("title"), MAX_NAME_CHARS)
    raw = batch.get("questions")
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_QUESTIONS_PER_ADD:
        raise QuestionsError(f"questions must be a list of 1 to {MAX_QUESTIONS_PER_ADD}")
    fields = [_question_fields(q) for q in raw]
    with state_lock(files.lock):
        seen = {a["id"] for a in load_state(files).adds if a["url"] == url}
        added, already, events = [], [], []
        for item in fields:
            if item["id"] in seen:
                already.append(item["id"])
                continue
            seen.add(item["id"])
            added.append(item["id"])
            events.append(
                {"op": "add", "at": _stamp(now), "url": url, "company": company, "title": title}
                | item
            )
        append_events(files.questions, events)
    return {"added": added, "already": already}


def _check_home_wait(files: QuestionFiles, question: Question, value: str) -> None:
    """Refuse unless the Home item holds `value` as an answer to jobhunt's own wait."""
    entry = {e.key: e for e in current_entries(files.brief)}.get(KEY_PREFIX + question.id)
    if not (
        entry
        and entry.resolved
        and entry.reason == ANSWERED_REASON
        and entry.content.answer == value
        and is_own_wait(entry, question)
    ):
        raise QuestionsError(
            "the Home item doesn't match this question; answer it on the Job hunt page"
        )


def answer_question(
    files: QuestionFiles,
    qid: str,
    value: str,
    now: datetime,
    replace: bool = False,
    from_home: bool = False,
) -> dict:
    """Save the owner's answer to profile.md and close the question's brief wait.

    Args:
        files: The files to use.
        qid: The question id.
        value: The answer as typed (checked with brief's rules for the question's kind).
        now: The time of the answer (aware).
        replace: Swap a different answer already in profile.md (the owner saw the diff).
        from_home: The answer came from a Home wait: save it only if that wait is
            jobhunt's own and holds this answer.

    Returns:
        {"result": {"id", "changed", "retry": [rows now ready to retry]}, "warnings": [...]}

    Raises:
        QuestionsError: unknown id, an answer that doesn't fit, profile.md missing, or
            (`from_home`) a Home item that isn't jobhunt's own wait for this question.
        AnswerConflict: profile.md has a different answer and `replace` is False.
    """
    with state_lock(files.lock):
        question = load_state(files).questions.get(qid) if ID_PATTERN.match(qid) else None
        if question is None:
            raise QuestionsError(f"no question {qid[:ERROR_QUOTE_CHARS]}")
        if from_home:
            _check_home_wait(files, question, value)
        try:
            stored = check_answer(ask_for(question), value)
        except ValueError as err:
            raise QuestionsError(str(err)) from err
        changed = write_answer(files.profile, question, stored, now.date(), replace)
        warnings = _close_wait(files, qid, value, now)
        view = load_state(files).view
        urls = {a.url for a in question.asked}
        retry = [row for row in view["retry"] if row["url"] in urls]
    return {"result": {"id": qid, "changed": changed, "retry": retry}, "warnings": warnings}


def _close_wait(files: QuestionFiles, qid: str, value: str, now: datetime) -> list[str]:
    """Close the question's Home wait as answered. No wait or already closed is fine."""
    try:
        answer_entry(files.brief, KEY_PREFIX + qid, value, now)
    except ValueError:
        return []
    except BriefLogError as err:  # a brief that can't be written must not undo the saved answer
        return [f"couldn't close the Home item: {err}"]
    return []


def skip_application(files: QuestionFiles, url: str, now: datetime) -> dict:
    """Mark an application skipped: the run won't retry it and its questions leave the cards.

    Raises:
        QuestionsError: no question was registered for that url.
    """
    with state_lock(files.lock):
        state = load_state(files)
        if url not in {a["url"] for a in state.adds}:
            raise QuestionsError("no registered question for that application")
        changed = url not in state.skipped
        if changed:
            append_events(files.questions, [{"op": "skip", "at": _stamp(now), "url": url}])
        try:
            warnings = sync_brief(files, now)["errors"]
        except BriefLogError as err:  # the skip is saved; the next sync fixes the brief
            warnings = [f"couldn't update the Home items: {err}"]
    return {"result": {"url": url, "changed": changed}, "warnings": warnings}

"""Answers to questions the owner writes themselves (the job-profile skill), not a run's.

Saved by the same writer and in the same line format as a run's form questions
(profile.py), so a run reads them the same way. Nothing goes in questions.jsonl and
there's no Home wait, unless a run already registered the same question: then it is
answered as that question (answer_question), which closes its wait too.
"""

from datetime import datetime

from signal_brief import AskSpec, check_answer
from signal_jsonstate import state_lock

from jobhunt_tool.questions.actions import answer_question
from jobhunt_tool.questions.load import load_state
from jobhunt_tool.questions.model import MAX_QUESTION_CHARS, Question, QuestionFiles, QuestionsError
from jobhunt_tool.questions.normalise import clean_text, question_id
from jobhunt_tool.questions.profile import write_answer

# Own answers may run long (an essay-style answer); brief's long-text rule caps and checks them.
OWN_ASK: AskSpec = {"type": "long_text", "decline": True}


def answer_own_question(
    files: QuestionFiles, text: str, value: str, now: datetime, replace: bool = False
) -> dict:
    """Save `value` as the answer to the owner's own question `text` in profile.md.

    Returns the same shape as answer_question:
    {"result": {"id", "changed", "retry"}, "warnings": [...]}.

    Raises:
        QuestionsError: the question or answer is empty or too long, or profile.md is missing.
        AnswerConflict: profile.md has a different answer and `replace` is False.
    """
    question_text = clean_text("question", text, MAX_QUESTION_CHARS)
    qid = question_id(question_text)
    with state_lock(files.lock):
        is_registered = qid in load_state(files).questions
    if is_registered:  # answer_question takes the lock itself, so it runs outside the block
        return answer_question(files, qid, value, now, replace)
    try:
        stored = check_answer(OWN_ASK, value)
    except ValueError as err:
        raise QuestionsError(str(err)) from err
    question = Question(qid, question_text, "long_text", (), (), ())
    with state_lock(files.lock):
        changed = write_answer(files.profile, question, stored, now.date(), replace)
    return {"result": {"id": qid, "changed": changed, "retry": []}, "warnings": []}

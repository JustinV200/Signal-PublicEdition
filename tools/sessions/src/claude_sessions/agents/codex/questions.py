"""item/tool/requestUserInput <-> Signal's Questions. A skip is an empty answers map, and
the turn goes on (measured).
"""

from collections.abc import Coroutine, Mapping
from typing import Any

from claude_sessions.agents.acp.approvals import OpenAsks
from claude_sessions.agents.adapter import Question, QuestionAsker, QuestionOption
from claude_sessions.agents.codex.turn import CodexTurn

SKIPPED: dict = {"answers": {}}


def answer_questions(
    params: Mapping, turn: CodexTurn, asks: OpenAsks, ask: QuestionAsker
) -> Coroutine[Any, Any, dict]:
    """The reply to one request; secret questions are left out."""
    questions = _parse(params.get("questions"))

    async def answered() -> dict:
        if not questions:
            return SKIPPED
        task = asks.start(ask(tuple(questions.values())))
        is_current, answers = await asks.answer(task)
        if not is_current or turn.is_interrupted or not answers:
            return SKIPPED
        given = {
            key: {"answers": [answers[question.text]]}
            for key, question in questions.items()
            if question.text in answers
        }
        return {"answers": given}

    return answered()


def _parse(listed: object) -> dict[str, Question]:
    """The questions by id; a malformed one is left out."""
    found: dict[str, Question] = {}
    texts: set[str] = set()
    for entry in listed if isinstance(listed, list) else []:
        if not isinstance(entry, Mapping) or entry.get("isSecret"):
            continue
        key, text = entry.get("id"), entry.get("question")
        if not isinstance(key, str) or not isinstance(text, str) or not text.strip():
            continue
        while text in texts:  # Answers come back keyed by the text.
            text += " (again)"
        texts.add(text)
        options = entry.get("options")
        offered = tuple(
            QuestionOption(o["label"], str(o.get("description") or ""))
            for o in (options if isinstance(options, list) else [])
            if isinstance(o, Mapping) and isinstance(o.get("label"), str)
        )
        found[key] = Question(text, str(entry.get("header") or ""), offered, False, None)
    return found

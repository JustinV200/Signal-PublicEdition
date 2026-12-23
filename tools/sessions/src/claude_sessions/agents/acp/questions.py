"""An ACP form elicitation <-> Signal's Questions and their answers.

Each property of the requested schema is one question; a list of allowed values gives its
options, and an array of them makes it multi-select.

A question with options can have a twin property "<key>_custom" for an answer of the owner's
own (OpenCode sends one per question). The twin isn't shown; an answer that is no option goes
back in it. answer_form asks the owner one form.
"""

import logging
from collections.abc import Mapping
from typing import Any, NamedTuple

from claude_sessions.agents.acp.approvals import OpenAsks
from claude_sessions.agents.acp.turn import Turn
from claude_sessions.agents.adapter import Question, QuestionAsker, QuestionOption

logger = logging.getLogger(__name__)

DECLINE = {"action": "decline"}
CANCEL = {"action": "cancel"}
JOINED = ", "  # How a multi-select answer arrives (see agents.adapter.Question).


_CUSTOM = "_custom"


class Form(NamedTuple):
    """An elicitation as Signal shows it.

    Attributes:
        questions: Keyed by the property each answers.
        custom: The properties that have a twin for the owner's own words.
    """

    questions: dict[str, Question]
    custom: frozenset[str]


async def answer_form(
    params: Mapping, turn: Turn | None, asks: OpenAsks, ask: QuestionAsker
) -> dict:
    """The reply to one elicitation/create.

    A decline is noted on the turn: the agent ends its turn at one, as at a refused call.

    Args:
        params: The request's params.
        turn: The turn whose prompt is out, or None when there is none.
        asks: Where the open ask is kept, so a cancel can withdraw it.
        ask: Asks the owner.
    """
    if turn is None or turn.is_stopping or params.get("sessionId") != turn.session_id:
        return DECLINE
    try:
        form = parse_questions(params)
    except ValueError as error:
        logger.warning("Declined a question from the local agent: %s", error)
        turn.note_skip()
        return DECLINE
    task = asks.start(ask(tuple(form.questions.values())))
    is_current, answers = await asks.answer(task)
    if not is_current:
        return CANCEL
    reply = answered(form, answers)
    # Noted before the reply is written, so the prompt's reply can't overtake it.
    if reply is DECLINE:
        turn.note_skip()
    return reply


def parse_questions(params: Mapping) -> Form:
    """The elicitation's questions and which of them take an answer of the owner's own.

    Raises:
        ValueError: It isn't a form with properties Signal can show.
    """
    schema = params.get("requestedSchema")
    properties = schema.get("properties") if isinstance(schema, Mapping) else None
    if params.get("mode") != "form" or not isinstance(properties, Mapping) or not properties:
        raise ValueError("the question isn't a form")
    custom = frozenset(
        key
        for key, entry in properties.items()
        if key + _CUSTOM in properties and _options(_values(entry))
    )
    twins = {key + _CUSTOM for key in custom}
    questions: dict[str, Question] = {}
    texts: set[str] = set()
    for key, entry in properties.items():
        if key in twins:
            continue
        question = _question(entry, _text(params.get("message")), texts)
        questions[key] = question
        texts.add(question.text)
    return Form(questions, custom)


def answered(form: Form, answers: Mapping[str, str] | None) -> dict:
    """The reply: the answers by property, or declined when the owner skipped them all."""
    content: dict[str, Any] = {}
    for key, question in form.questions.items():
        answer = (answers or {}).get(question.text)
        if answer is None:
            continue
        labels = [option.label for option in question.options]
        given = _picked(answer, labels) if question.is_multi_select else [answer]
        own: list[str] = []
        if key in form.custom:
            own = [part for part in given if part not in labels]
            given = [part for part in given if part in labels]
        if given:
            content[key] = given if question.is_multi_select else given[0]
        if own:
            content[key + _CUSTOM] = JOINED.join(own)
    return {"action": "accept", "content": content} if content else DECLINE


def _picked(answer: str, labels: list[str]) -> list[str]:
    """A multi-select answer's parts; a label that holds ", " itself stays whole."""
    parts: list[str] = []
    longest_first = sorted(labels, key=len, reverse=True)
    while answer:
        part = next(
            (x for x in longest_first if answer == x or answer.startswith(x + JOINED)),
            answer.split(JOINED, 1)[0],
        )
        parts.append(part)
        answer = answer[len(part) + len(JOINED) :]
    return parts


def _question(entry: object, message: str, texts: set[str]) -> Question:
    if not isinstance(entry, Mapping):
        raise ValueError("a question isn't an object")
    title, description = _text(entry.get("title")), _text(entry.get("description"))
    text = description or title or message
    if not text:
        raise ValueError("a question has no text")
    while text in texts:  # Answers come back keyed by the text.
        text += " (again)"
    is_multi_select = entry.get("type") == "array"
    values = _values(entry)
    header = title if description else ""
    return Question(text, header, _options(values), is_multi_select, None)


def _values(entry: object) -> object:
    """Where a property lists its allowed values: in its items when it's an array."""
    if not isinstance(entry, Mapping):
        return None
    return entry.get("items") if entry.get("type") == "array" else entry


def _options(values: object) -> tuple[QuestionOption, ...]:
    if not isinstance(values, Mapping):
        return ()
    titled = values.get("oneOf") or values.get("anyOf")
    if isinstance(titled, list):
        return tuple(
            QuestionOption(o["const"], _about(o))
            for o in titled
            if isinstance(o, Mapping) and isinstance(o.get("const"), str)
        )
    plain = values.get("enum")
    listed = plain if isinstance(plain, list) else []
    return tuple(QuestionOption(value, "") for value in listed if isinstance(value, str))


def _about(option: Mapping) -> str:
    """What an option says beside its label: its description, else a title that adds something."""
    title = _text(option.get("title"))
    return _text(option.get("description")) or ("" if title == option["const"] else title)


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""

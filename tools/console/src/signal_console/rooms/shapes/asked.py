"""A room agent's question and its asker's answer, as the agent thread carries them.

Part of rooms/shapes. Every string is the agent's or a member's own words and passes unchanged.
"""

from typing import Any

from signal_console.rooms.shapes.fields import flag_or_none, hex_or_none, obj

MOST_QUESTIONS = 4
ANSWER_NUMBERS = ("1", "2", "3", "4")


def _option(raw: object) -> dict[str, str] | None:
    source = obj(raw)
    label, description = source.get("label"), source.get("description")
    if not (isinstance(label, str) and label and isinstance(description, str)):
        return None
    return {"label": label, "description": description}


def _question(raw: object) -> dict[str, Any] | None:
    """One whole question, or None: a part of one could be read as another question."""
    source = obj(raw)
    text, header = source.get("question"), source.get("header")
    offered = source.get("options")
    options = [_option(item) for item in offered] if isinstance(offered, list) else []
    multi, pick = flag_or_none(source.get("multi")), source.get("recommended")
    if not (isinstance(text, str) and text and isinstance(header, str)):
        return None
    if not 2 <= len(options) <= 4 or None in options or multi is None:
        return None
    if pick is not None and not isinstance(pick, str):
        return None
    return {
        "question": text,
        "header": header,
        "options": options,
        "multi": multi,
        "recommended": pick,
    }


def _questions(raw: object) -> list[dict[str, Any]] | None:
    """The 1 to 4 questions of a `question` item, or None when any isn't whole."""
    if not isinstance(raw, list) or not 1 <= len(raw) <= MOST_QUESTIONS:
        return None
    built = [_question(item) for item in raw]
    return None if None in built else built


def _is_answers(value: object) -> bool:
    """Text by question number, at least one."""
    return (
        isinstance(value, dict)
        and bool(value)
        and all(k in ANSWER_NUMBERS and isinstance(v, str) for k, v in value.items())
    )


def asked_fields(kind: str, source: dict) -> dict[str, Any] | None:
    """`{questions, question, answers}` of a message, each None where it doesn't apply.

    None when `kind` needs one that can't be used, so that a broken answer never reads as
    "didn't answer" (which is a null `answers`, sent as such).
    """
    fields: dict[str, Any] = {"questions": None, "question": None, "answers": None}
    if kind == "question":
        fields["questions"] = _questions(source.get("questions"))
        return fields if fields["questions"] else None
    if kind not in ("answer", "skip"):
        return fields
    fields["question"] = hex_or_none(source.get("question"))
    if fields["question"] is None:
        return None
    if kind == "answer":
        answers = source.get("answers")
        if "answers" not in source or not (answers is None or _is_answers(answers)):
            return None
        fields["answers"] = answers
    return fields

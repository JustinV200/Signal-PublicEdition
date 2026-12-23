"""Claude's AskUserQuestion tool input <-> agent-neutral Questions and their answers (D8).

The CLI sends the ask to can_use_tool before showing anything, with the input
{"questions": [{"question", "header", "options": [{"label", "description"}],
"multiSelect"}]}. The answer goes back as the tool's updated input with an
`answers` map keyed by each question's full text; an empty map means skipped,
and the CLI tells the agent "The user did not answer the questions."
(sdk-questions-commands.md items 1 to 3). Claude marks the option it
recommends by ending its label with "(Recommended)".
"""

from collections.abc import Mapping
from typing import Any

from claude_sessions.agents.adapter import Question, QuestionOption

ANSWERS_KEY = "answers"
RECOMMENDED_SUFFIX = "(recommended)"


def parse_questions(tool_input: Mapping[str, Any]) -> tuple[Question, ...]:
    """The questions in one AskUserQuestion call.

    Args:
        tool_input: The tool's input as the agent sent it.

    Returns:
        One Question per entry, in order.

    Raises:
        ValueError: The input isn't the tool's shape (no questions, or a field of the
            wrong type), so it can't be shown.
    """
    entries = tool_input.get("questions")
    if not isinstance(entries, list) or not entries:
        raise ValueError("AskUserQuestion input has no questions list")
    return tuple(_question(entry) for entry in entries)


def answered_input(
    tool_input: Mapping[str, Any], answers: Mapping[str, str] | None
) -> dict[str, Any]:
    """The tool's updated input carrying the owner's answers.

    Args:
        tool_input: The tool's input as the agent sent it.
        answers: Each answered question's answer keyed by its text; None or empty
            for skipped.

    Returns:
        The input plus an `answers` map (empty when skipped).
    """
    return {**tool_input, ANSWERS_KEY: dict(answers or {})}


def _question(entry: object) -> Question:
    """One question entry as a Question."""
    if not isinstance(entry, dict):
        raise ValueError("a question entry isn't an object")
    text, header = entry.get("question"), entry.get("header", "")
    options = entry.get("options")
    is_multi_select = entry.get("multiSelect", False)
    if not isinstance(text, str) or not text.strip() or not isinstance(header, str):
        raise ValueError("a question has no text")
    if not isinstance(options, list) or not isinstance(is_multi_select, bool):
        raise ValueError(f"question {text!r} has no options list")
    parsed = tuple(_option(option) for option in options)
    recommended = next((option.label for option in parsed if _is_recommended(option.label)), None)
    return Question(text, header, parsed, is_multi_select, recommended)


def _option(option: object) -> QuestionOption:
    """One option entry as a QuestionOption."""
    if not isinstance(option, dict):
        raise ValueError("an option isn't an object")
    label, description = option.get("label"), option.get("description", "")
    if not isinstance(label, str) or not label.strip() or not isinstance(description, str):
        raise ValueError("an option has no label")
    return QuestionOption(label, description)


def _is_recommended(label: str) -> bool:
    """Claude's convention: the recommended option's label ends with "(Recommended)"."""
    return label.strip().lower().endswith(RECOMMENDED_SUFFIX)

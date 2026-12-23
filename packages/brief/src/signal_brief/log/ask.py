"""Asks and answers: what a wait can ask the owner, and how the answer is checked.

A wait may carry an `ask` so the console can show answer controls. The ask is a small
dict (AskSpec); `check_answer` turns what the owner sent into the value stored on the
wait. Pure: nothing here reads or writes the log.
"""

import re
from datetime import date
from typing import Any

from signal_brief.text import check_text

AskSpec = dict[str, Any]

ASK_TYPES = ("yes_no", "choice", "text", "done", "long_text", "date")
MIN_OPTIONS, MAX_OPTIONS = 2, 6
MAX_OPTION_CHARS = 40
MAX_ANSWER_CHARS = 500
MAX_LONG_ANSWER_CHARS = 1000
YES_NO = ("yes", "no")
DONE_ANSWER = "done"
# What a declined answer is stored as, for an ask that sets "decline": true.
DECLINE_ANSWER = "Decline to answer"
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# The sessions daemon's agent id pattern: the only ids a logger may hold.
LOGGER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def check_ask(ask: object) -> None:
    """Raise ValueError (in words) unless `ask` is a well-formed ask."""
    if not isinstance(ask, dict) or ask.get("type") not in ASK_TYPES:
        raise ValueError(f"ask type must be one of {', '.join(ASK_TYPES)}")
    _check_keys(ask)
    if ask["type"] == "choice":
        _check_options(ask["options"])


def is_valid_ask(ask: object) -> bool:
    """check_ask without raising."""
    try:
        check_ask(ask)
    except ValueError:
        return False
    return True


def check_answer(ask: AskSpec, value: object) -> str:
    """The answer as it's stored, if it fits `ask`.

    Raises:
        ValueError: `value` isn't text or doesn't fit the ask (the message says how).
    """
    if not isinstance(value, str):
        raise ValueError("answer must be text")
    if ask.get("decline") and value.strip() == DECLINE_ANSWER:
        return DECLINE_ANSWER
    kind = ask["type"]
    if kind == "date":
        return _check_date(value)
    if kind == "yes_no":
        word = value.strip().lower()
        if word not in YES_NO:
            raise ValueError("answer yes or no")
        return word
    if kind == "choice":
        if value not in ask["options"]:
            shown = ", ".join(option[:MAX_OPTION_CHARS] for option in ask["options"])
            raise ValueError(f"pick one of: {shown}")
        return value
    if kind == "done":
        if value != DONE_ANSWER:
            raise ValueError(f"answer {DONE_ANSWER}")
        return value
    long = kind == "long_text"  # only long text keeps its line breaks
    limit = MAX_LONG_ANSWER_CHARS if long else MAX_ANSWER_CHARS
    text = check_text("answer", value, limit, allow_newlines=long).strip()
    if not text:
        raise ValueError("answer is empty")
    return text


def _check_keys(ask: AskSpec) -> None:
    """The keys an ask may hold: type, options (choice only) and decline (true, never on done)."""
    if "decline" in ask:
        if ask["type"] == "done":
            raise ValueError("a done ask can't take decline")
        if ask["decline"] is not True:
            raise ValueError("decline must be true when set")
    wanted = {"type", "options"} if ask["type"] == "choice" else {"type"}
    if set(ask) - {"decline"} != wanted:
        raise ValueError(f"a {ask['type']} ask takes exactly: {', '.join(sorted(wanted))}")


def _check_date(value: str) -> str:
    stripped = value.strip()
    try:
        if not DATE_PATTERN.fullmatch(stripped):
            raise ValueError
        date.fromisoformat(stripped)
    except ValueError:
        raise ValueError("answer a date as YYYY-MM-DD") from None
    return stripped


def _check_options(options: object) -> None:
    if not isinstance(options, list) or not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
        raise ValueError(f"a choice needs {MIN_OPTIONS} to {MAX_OPTIONS} options")
    cleaned = [check_text("option", o, MAX_OPTION_CHARS).strip() for o in options]
    if not all(cleaned):
        raise ValueError("an option is empty")
    if len(set(cleaned)) != len(cleaned):
        raise ValueError("options must differ")

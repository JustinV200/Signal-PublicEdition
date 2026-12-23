"""Pure text rules: clean outside text, make a question's id, guess the field kind."""

import hashlib
import re
import unicodedata

from signal_brief import is_valid_ask, strip_forbidden

from jobhunt_tool.questions.model import MAX_QUESTION_CHARS, QuestionsError

_CURLY = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
_REQUIRED_TAIL = re.compile(r"(\s*\*|\s*\(required\))$")
_DATE = re.compile(r"\b(date|start date|when can you start|available to start)\b")
_YES_NO_START = re.compile(r"^(are|is|do|does|did|have|has|had|will|would|can|could|were|was)\b")
_LONG = re.compile(
    r"\b(describe|tell us|walk us|explain|why|share your|what's the most|how do you)\b"
)
_LONG_QUESTION_CHARS = 120


def clean_text(name: str, value: object, max_chars: int) -> str:
    """`value` as one tidy line: NFKC, line breaks and control characters made spaces.

    Raises:
        QuestionsError: not text, empty after cleaning, or longer than `max_chars`.
    """
    if not isinstance(value, str):
        raise QuestionsError(f"{name} must be text")
    text = unicodedata.normalize("NFKC", value)
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c for c in text)
    text = " ".join(strip_forbidden(text).split())
    if not text:
        raise QuestionsError(f"{name} is empty")
    if len(text) > max_chars:
        raise QuestionsError(f"{name} is {len(text)} characters (at most {max_chars})")
    return text


def normalise(text: str) -> str:
    """The form a question is compared in: so the same question asked twice has one id."""
    cleaned = clean_text("question", text, MAX_QUESTION_CHARS).casefold().translate(_CURLY)
    previous = None
    while previous != cleaned:  # drop "*" and "(required)" however many are stacked
        previous = cleaned
        cleaned = _REQUIRED_TAIL.sub("", cleaned).strip()
    return " ".join(cleaned.split()).strip(" .:?!")


def question_id(text: str) -> str:
    """`q-` plus the first 10 hex characters of the sha1 of the normalised text."""
    return "q-" + hashlib.sha1(normalise(text).encode("utf-8")).hexdigest()[:10]


def fits_choice(options: list[str]) -> bool:
    """True when brief accepts `options` as a choice ask (its own check: count, length, repeats)."""
    return is_valid_ask({"type": "choice", "options": options})


def infer_kind(text: str, form_options: list[str]) -> str:
    """Guess the answer kind from the form's options and the wording (first rule that fits)."""
    if {o.casefold() for o in form_options} == {"yes", "no"}:
        return "yes_no"
    if form_options:
        return "choice" if fits_choice(form_options) else "text"
    lowered = text.casefold()
    if _DATE.search(lowered):
        return "date"
    if _YES_NO_START.match(lowered):
        return "yes_no"
    if _LONG.search(lowered) or len(text) > _LONG_QUESTION_CHARS:
        return "long_text"
    return "text"

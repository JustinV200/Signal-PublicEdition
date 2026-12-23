"""Text rules for owner-channel posts: no approval look-alikes, and plain text (no markdown).

Only `rcs approval ask` (phase 3, P3-T5) may write an approval prompt, so every
other post that looks like one is withheld (DESIGN.md 9.2 step 3 and 10):
"approve?", "reply YES", "reply NO", or a `YES <code>` / `NO <code>` shape,
case-insensitive. Codes are 4 characters of APPROVAL_CODE_ALPHABET (no 0/O, 1/I)
with at least one digit, so "yes that worked" or "no rush" pass but "no h7q2"
doesn't: a withheld reply costs less than a fake prompt.

Matching runs on folded copies of the text, never on what's sent, so look-alikes
can't slip past: invisible characters both removed and read as spaces (a
zero-width space can hide inside a word or between two), compatibility forms
folded (fullwidth `ＹＥＳ`, `？`), accents dropped, common Cyrillic and Greek
look-alikes mapped to Latin, case folded, and lines joined with their leading
bullets removed (merged notify texts put each part on its own `- ` line).
"""

import re
import unicodedata

from signal_brief import strip_forbidden

# 4 characters from this alphabet, at least one a digit, make an approval code (DESIGN.md 9.3).
APPROVAL_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
APPROVAL_CODE_DIGITS = "23456789"
APPROVAL_CODE_LENGTH = 4
_APPROVAL_PATTERNS = (
    re.compile(r"approve\s*\?", re.IGNORECASE),
    re.compile(r"\breply\s+(yes|no)\b", re.IGNORECASE),
    # The lookahead needs a digit among the code's characters, so ordinary replies
    # like "no rush" or "yes that worked" pass.
    re.compile(
        rf"\b(yes|no)\s+(?=[{APPROVAL_CODE_ALPHABET}]{{0,{APPROVAL_CODE_LENGTH - 1}}}"
        rf"[{APPROVAL_CODE_DIGITS}])[{APPROVAL_CODE_ALPHABET}]{{{APPROVAL_CODE_LENGTH}}}\b",
        re.IGNORECASE,
    ),
)
# Cyrillic and Greek letters that look like Latin ones (upper and lower case), mapped to them.
_CONFUSABLES = str.maketrans(
    "АВЕКМНОРСТУХЅІЈҮаеорсухѕіјүԛԝΑΒΕΖΗΙΚΜΝΟΡΤΥΧαεικνορτυχγ",
    "ABEKMHOPCTYXSIJYaeopcyxsijyqwABEZHIKMNOPTYXaeikvoptuxy",
)
# A blank character strip_forbidden keeps; it shows as a space on a phone.
_BRAILLE_BLANK = "⠀"
_LEADING_BULLET = re.compile(r"^\s*[-*+•]\s+")
# (pattern, replacement), applied in order.
_MARKDOWN_RULES = (
    (re.compile(r"^\s*```.*$", re.MULTILINE), ""),
    (re.compile(r"`([^`]*)`"), r"\1"),
    (re.compile(r"\*\*(.+?)\*\*|__(.+?)__"), r"\1\2"),
    (re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])"), r"\1"),
    (re.compile(r"^\s{0,3}#{1,6}\s+", re.MULTILINE), ""),
    (re.compile(r"^\s{0,3}>\s?", re.MULTILINE), ""),
    (re.compile(r"^(\s*)[*+]\s+", re.MULTILINE), r"\1- "),
    (re.compile(r"!?\[([^\]]*)\]\(([^)\s]*)\)"), r"\1 (\2)"),
    (re.compile(r"\n{3,}"), "\n\n"),
)


def clean_post(text: str) -> str:
    """`text` with forbidden and invisible characters removed, line breaks kept, trimmed.

    Braille blanks become spaces.
    """
    return "\n".join(strip_forbidden(line).rstrip() for line in _split_lines(text)).strip()


def _split_lines(text: str) -> list[str]:
    """`text`'s lines, whatever line breaks it uses, with Braille blanks as spaces."""
    text = text.replace(_BRAILLE_BLANK, " ")
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def has_approval_wording(text: str) -> bool:
    """Whether `text` looks like an approval prompt or answer, look-alikes included."""
    return any(
        pattern.search(form) for form in _match_forms(text) for pattern in _APPROVAL_PATTERNS
    )


def _match_forms(text: str) -> list[str]:
    """`text` folded for matching, once with invisible characters removed, once as spaces."""
    lines = _split_lines(text)
    return [
        " ".join(_LEADING_BULLET.sub("", _fold(line, gap)) for line in lines) for gap in ("", " ")
    ]


def _fold(line: str, gap: str) -> str:
    """One line with forbidden characters swapped for `gap`, then normalised and casefolded."""
    visible = "".join(char if strip_forbidden(char) else gap for char in line)
    decomposed = unicodedata.normalize("NFKD", visible)
    bare = "".join(char for char in decomposed if not unicodedata.combining(char))
    return bare.translate(_CONFUSABLES).casefold()


def strip_markdown(text: str) -> str:
    """`text` as plain text: fences, code ticks, bold/italic, headings and quotes removed.

    Links become "text (url)" and `*`/`+` bullets become "- ". Single
    underscores are left alone, so snake_case names survive; `__x__` is read as
    bold and loses its underscores.
    """
    for pattern, replacement in _MARKDOWN_RULES:
        text = pattern.sub(replacement, text)
    return text.strip()

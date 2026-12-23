"""clean_text: makes untrusted text (headlines, model reasons, error lines) safe for one SMS.

News headlines and model-written reasons are outside text going out over SMS. Every Unicode
"other" character (category C: controls, newlines, bidi overrides, zero-width marks, the
BOM) and every line or paragraph separator becomes a space, so a text stays one plain line
that can't carry escape codes or flip its own direction. Links with a scheme or a bare
"www." host are dropped whole (a URL can carry a token); a bare domain ("x.io/a?k=1") is
not caught here. Configured secrets are masked later, by Desk.text, on every text.
"""

import re
import unicodedata

# Any URL-looking token: a scheme, or a bare www. host. Dropped whole, query string and all.
URL_PATTERN = re.compile(r"(?:[a-z][a-z0-9+.-]*://|www\.)\S*", re.IGNORECASE)
# Unicode categories turned into spaces: all "other" (C*), plus the line (Zl, U+2028) and
# paragraph (Zp, U+2029) separators.
UNSAFE_CATEGORIES = ("C", "Zl", "Zp")
ELLIPSIS = "..."


def clean_text(text: str, limit: int) -> str:
    """text as one plain line of at most limit characters.

    Args:
        text: Untrusted text.
        limit: Most characters kept (at least len(ELLIPSIS)); longer text is cut and ends
            in "...".

    Returns:
        The cleaned text ("" when nothing printable is left).
    """
    text = "".join(" " if _is_unsafe(char) else char for char in URL_PATTERN.sub("", text))
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - len(ELLIPSIS)].rstrip() + ELLIPSIS


def _is_unsafe(char: str) -> bool:
    """True for a character that must not reach an SMS (see UNSAFE_CATEGORIES)."""
    return unicodedata.category(char).startswith(UNSAFE_CATEGORIES)

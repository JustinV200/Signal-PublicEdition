"""Clean an agent's answer before it is sent or shown: hidden characters out, size capped.

Part of code/ask. Used on both sides: the answering side before it stores the answer, and the
asking side again, since the peer isn't trusted.
"""

import unicodedata

from signal_rooms.code.ask.model import MAX_ANSWER_BYTES

# Cc: control, Cf: bidi and zero-width, Cs: lone surrogates (they can't be encoded).
_DROPPED = ("Cc", "Cf", "Cs")
_KEPT = "\n\t"


def drop_hidden(text: str) -> str:
    """`text` without control, bidi and zero-width characters (newline and tab stay)."""
    return "".join(c for c in text if c in _KEPT or unicodedata.category(c) not in _DROPPED)


def clean_answer(text: str) -> tuple[str, bool]:
    """The text without hidden characters, cut to MAX_ANSWER_BYTES of UTF-8.

    Returns:
        (the cleaned text, True when it was cut).
    """
    plain = drop_hidden(text)
    raw = plain.encode("utf-8")
    if len(raw) <= MAX_ANSWER_BYTES:
        return plain, False
    # "ignore" drops the half character a byte cut can leave at the end.
    return raw[:MAX_ANSWER_BYTES].decode("utf-8", errors="ignore"), True

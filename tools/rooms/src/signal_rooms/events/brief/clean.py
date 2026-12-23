"""Make outside text safe to hand the brief: one line, nothing invisible, capped.

Part of events/brief. shortcut: the character rule is copied from packages/brief
signal_brief/text.py (tools stay standalone); update both if the brief's rule changes.
"""

import re
import unicodedata

# Control, format (bidi, zero-width), surrogate, private use, unassigned, line separators.
_FORBIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"})
# Letters and marks that render as nothing.
_INVISIBLE = re.compile(
    "[\ufe00-\ufe0f\U000e0100-\U000e01ef\u180b-\u180d\u180f"
    "\u034f\u17b4\u17b5\u115f\u1160\u3164\uffa0\U00016fe4]"
)


def _is_forbidden(char: str) -> bool:
    return unicodedata.category(char) in _FORBIDDEN_CATEGORIES or bool(_INVISIBLE.match(char))


def one_line(text: str, limit: int) -> str:
    """`text` with whitespace runs as single spaces, forbidden characters gone, cut to `limit`."""
    kept = "".join(" " if c.isspace() else c for c in text if c.isspace() or not _is_forbidden(c))
    return " ".join(kept.split())[:limit]

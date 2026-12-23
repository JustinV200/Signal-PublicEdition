"""The sentences shown for typing and receipts.

Part of presence/. Names are what members call themselves; the callers treat them as data.
"""

from collections.abc import Sequence

MAX_TYPING_NAMES = 2
MAX_SEEN_NAMES = 3


def typing_text(names: Sequence[str]) -> str:
    """ "Sam is typing...", two names, or "Several people are typing..."; "" for nobody."""
    if not names:
        return ""
    if len(names) > MAX_TYPING_NAMES:
        return "Several people are typing..."
    verb = "is" if len(names) == 1 else "are"
    return f"{' and '.join(names)} {verb} typing..."


def seen_text(names: Sequence[str], is_everyone: bool) -> str:
    """ "Seen by everyone", up to three names, or a count."""
    if is_everyone:
        return "Seen by everyone"
    if len(names) > MAX_SEEN_NAMES:
        return f"Seen by {len(names)}"
    return f"Seen by {', '.join(names)}"

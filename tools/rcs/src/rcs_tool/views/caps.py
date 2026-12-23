"""Length caps for text an agent reads: per message, and per result (oldest dropped first)."""

import json
from typing import Any

MAX_MESSAGE_CHARS = 2_000
MAX_RESULT_CHARS = 30_000
ELLIPSIS = "…"


def cap_text(text: str, max_chars: int) -> str:
    """`text` cut to `max_chars`, ending in an ellipsis when it was cut."""
    if len(text) <= max_chars:
        return text
    return text[: max_chars - len(ELLIPSIS)] + ELLIPSIS


def drop_oldest(records: list[dict[str, Any]], max_chars: int) -> tuple[list[dict[str, Any]], int]:
    """Drop records from the front until their JSON fits in `max_chars`.

    Args:
        records: Oldest first.
        max_chars: The most characters of JSON the kept records may take.

    Returns:
        The kept records (still oldest first) and how many were dropped.
    """
    sizes = [len(json.dumps(record, ensure_ascii=False)) for record in records]
    total = sum(sizes)
    dropped = 0
    while dropped < len(records) and total > max_chars:
        total -= sizes[dropped]
        dropped += 1
    return records[dropped:], dropped

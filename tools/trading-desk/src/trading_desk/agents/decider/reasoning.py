"""The decider's readable-reasoning fields: their caps and the boundary check (D81).

Display-only text: a bad or missing field becomes "" and never drops a trade (the display
falls back to the rationale). Shared by parse.py and the one-time backfill (agents.reasoning).
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

# Field -> most characters kept. catalyst + why fit the 140-char one-liner most of the time.
REASONING_CAPS: Mapping[str, int] = MappingProxyType(
    {"catalyst": 120, "why": 140, "risks": 400, "exit_plan": 300, "sizing": 200}
)
ELLIPSIS = "..."


def reasoning_fields(raw: Mapping[str, Any]) -> dict[str, str]:
    """Each REASONING_CAPS key of `raw` as one clean line: whitespace collapsed, cut to its
    cap ending in "...". Missing, None or non-string -> "". Never raises."""
    return {key: reasoning_text(raw.get(key), cap) for key, cap in REASONING_CAPS.items()}


def reasoning_text(value: object, cap: int) -> str:
    """One value as above ("" unless a string)."""
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    if len(text) <= cap:
        return text
    return text[: cap - len(ELLIPSIS)].rstrip() + ELLIPSIS

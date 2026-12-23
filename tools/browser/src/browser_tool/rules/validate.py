"""Checks and canonical forms for the editable rule values (sites, origins, asks, timeout).

Every function returns plain words for the page and dialog, never raises on bad
input. Used by rules/model.py to validate a proposal.
"""

from collections.abc import Sequence
from urllib.parse import urlsplit

from browser_tool.config import ALL_CATEGORIES
from browser_tool.policy import normalize_host, parse_host_pattern

MAX_HOST_ENTRIES = 500
MAX_ORIGINS = 20
MAX_ENTRY_CHARS = 253
MAX_SHOWN_CHARS = 60
MIN_TIMEOUT_S = 10
MAX_TIMEOUT_S = 600
ORIGIN_SCHEMES = ("http", "https")
TIMEOUT_WORDS = f"must be a whole number of seconds from {MIN_TIMEOUT_S} to {MAX_TIMEOUT_S}"


def _too_many(count: int, limit: int) -> str | None:
    return f"has more than {limit} entries" if count > limit else None


def host_list_problem(values: Sequence[str]) -> tuple[tuple[str, ...], str | None]:
    """Canonicalise a site list (allow or deny).

    Args:
        values: Entries like "Example.COM" or "*.github.com".

    Returns:
        (canonical entries with duplicates dropped, first problem or None).
    """
    problem = _too_many(len(values), MAX_HOST_ENTRIES)
    if problem:
        return (), problem
    canonical: list[str] = []
    for text in values:
        try:
            if len(text) > MAX_ENTRY_CHARS:
                raise ValueError(text)
            entry = str(parse_host_pattern(text))
        except ValueError:
            return (), (
                f'"{text[:MAX_SHOWN_CHARS]}" isn\'t a site: use example.com or *.example.com '
                "(no https://, path or port)"
            )
        if entry not in canonical:
            canonical.append(entry)
    return tuple(canonical), None


def canonical_origin(text: str) -> str:
    """The origin as `scheme://host[:port]`, matching policy.origin_of.

    Raises:
        ValueError: Not a bare http(s) origin (userinfo, path, query or fragment given).
    """
    if len(text) > MAX_ENTRY_CHARS or any(mark in text for mark in "?#@"):
        raise ValueError(text)
    parts = urlsplit(text)
    if parts.scheme not in ORIGIN_SCHEMES or parts.path not in ("", "/"):
        raise ValueError(text)
    host = normalize_host(parts.hostname or "")
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{host}{port}"


def origin_list_problem(values: Sequence[str]) -> tuple[tuple[str, ...], str | None]:
    """Canonicalise the no-confirm origins: (deduped entries, first problem or None)."""
    problem = _too_many(len(values), MAX_ORIGINS)
    if problem:
        return (), problem
    canonical: list[str] = []
    for text in values:
        try:
            origin = canonical_origin(text)
        except ValueError:
            return (), (
                f'"{text[:MAX_SHOWN_CHARS]}" isn\'t a site address: '
                "use https://chat.example.com (no path)"
            )
        if origin not in canonical:
            canonical.append(origin)
    return tuple(canonical), None


def category_problem(values: Sequence[str]) -> tuple[tuple[str, ...], str | None]:
    """Order the always-ask categories as ALL_CATEGORIES does; unknown names are a problem."""
    unknown = sorted(set(values) - set(ALL_CATEGORIES))
    if unknown:
        return (), (
            f"has unknown categories {', '.join(unknown)}; use any of {', '.join(ALL_CATEGORIES)}"
        )
    return tuple(name for name in ALL_CATEGORIES if name in values), None


def timeout_problem(value: object) -> str | None:
    """Words unless `value` is a whole number (not a bool) of seconds in range."""
    if isinstance(value, bool) or not isinstance(value, int):
        return TIMEOUT_WORDS
    return None if MIN_TIMEOUT_S <= value <= MAX_TIMEOUT_S else TIMEOUT_WORDS

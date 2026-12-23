"""Codex's newest rate-limit reading, kept in memory only.

It never goes to the usage tool, which counts Claude's plan. The catalog shows it and
pick() reads it. No imports from claude_sessions, so every layer can use it.
"""

from collections.abc import Mapping
from datetime import UTC, datetime

# Window name -> (utilization as a fraction, reset time in epoch seconds).
_newest: dict[str, tuple[float, int]] = {}


def remember(windows: Mapping[str, tuple[float, int]]) -> None:
    """Keep the windows of one reading; a window it lacks keeps its last figure."""
    _newest.update(windows)


def forget() -> None:
    """Drop the reading (tests)."""
    _newest.clear()


def limits() -> list[dict]:
    """The reading as the catalog's `limits`."""
    return [
        {"window": name, "used": used, "resets_at": resets_at}
        for name, (used, resets_at) in _newest.items()
    ]


def windows() -> dict[str, dict]:
    """The reading in the usage check's shape, for models.picks.band."""
    now = datetime.now(UTC).timestamp()
    return {
        name: {
            "used_pct": round(used * 100, 1),
            "resets_at": datetime.fromtimestamp(resets_at, UTC).isoformat() if resets_at else None,
            "is_fresh": True,
        }
        for name, (used, resets_at) in _newest.items()
        if not resets_at or resets_at > now
    }


def reset_words() -> str:
    """ " It resets Thu 09:00." for the fullest window, or "" when that isn't known."""
    full = max(_newest.values(), default=None)
    if full is None or full[0] < 1 or full[1] <= datetime.now(UTC).timestamp():
        return ""
    return f" It resets {datetime.fromtimestamp(full[1]).astimezone():%a %H:%M}."

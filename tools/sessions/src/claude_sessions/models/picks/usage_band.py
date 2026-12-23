"""How much of the plan is left, as one of three bands and the words for the model label.

pick.py chooses by the band. The windows are `usage check --json`'s own.
"""

from collections.abc import Mapping
from datetime import datetime, timedelta
from enum import IntEnum
from typing import Any

from claude_sessions.models.choices import NO_CAP

# A window's name in the usage tool -> its words and how soon a reset makes "low" not matter.
WINDOWS = {
    "five_hour": ("5-hour", timedelta(minutes=30)),
    "seven_day": ("weekly", timedelta(hours=12)),
}
LOW_WITHIN_PCT = 20
FULL_PCT = 100
UNKNOWN_WORDS = "usage unknown"


class Band(IntEnum):
    """How much is left; a higher one is worse."""

    PLENTY = 0
    LOW = 1  # Within LOW_WITHIN_PCT of a limit that doesn't reset soon.
    USED_UP = 2  # At or over a limit.


def band(
    windows: Mapping[str, Any],
    limits: Mapping[str, float],
    cap: float | str | None,
    now: datetime,
) -> tuple[Band, str]:
    """The band of the worst window, and words such as "Claude weekly 74% used, resets Thu 09:00".

    Args:
        windows: The usage check's "windows": name -> {used_pct, resets_at, is_fresh} or None.
        limits: The percent per window at which it is used up.
        cap: The owner's cap: None (use `limits`), a percent replacing both, or "none".
        now: The current time, with a time zone.

    Returns:
        (PLENTY, UNKNOWN_WORDS) when no window has a fresh reading and none is used up.
    """
    seen = []
    is_fresh = False
    for name, (title, soon) in WINDOWS.items():
        window = windows.get(name)
        used = window.get("used_pct") if isinstance(window, Mapping) else None
        if not isinstance(used, int | float):
            continue
        is_fresh = is_fresh or window.get("is_fresh") is True
        resets = _moment(window.get("resets_at"))
        level = _level(used, limits[name], cap, resets is not None and resets - now <= soon)
        words = f"Claude {title} {used:g}% used{_reset_words(resets, now)}"
        # Of two equally bad windows, the later reset is the one that has to be waited for.
        seen.append((level, resets.timestamp() if resets else 0.0, used, words))
    worst = max(seen, default=None)
    if worst is None or (not is_fresh and worst[0] is not Band.USED_UP):
        return Band.PLENTY, UNKNOWN_WORDS
    return worst[0], worst[3]


def _level(used: float, limit: float, cap: float | str | None, is_reset_near: bool) -> Band:
    if cap == NO_CAP:
        return Band.USED_UP if used >= FULL_PCT else Band.PLENTY
    limit = limit if cap is None else cap
    if used >= limit:
        return Band.USED_UP
    if used >= limit - LOW_WITHIN_PCT and not is_reset_near:
        return Band.LOW
    return Band.PLENTY


def _moment(text: object) -> datetime | None:
    """An ISO time with its zone, or None."""
    try:
        moment = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else None


def _reset_words(resets: datetime | None, now: datetime) -> str:
    """ ", resets 18:00" for today, else ", resets Thu 09:00"; "" when unknown."""
    if resets is None:
        return ""
    # The PC's zone as it is at the reset, so a clock change in between is counted.
    local = resets.astimezone()
    today = now.astimezone().date()
    clock = f"{local:%H:%M}" if local.date() == today else f"{local:%a %H:%M}"
    return f", resets {clock}"

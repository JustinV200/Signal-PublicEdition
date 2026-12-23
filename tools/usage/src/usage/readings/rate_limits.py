"""Turn what a status line, the stream or `claude /usage` reports into stored usage windows.

Usage is account-wide, but each reporter only knows the values from its own last
API response, and an idle status line re-sends those stale values on every
refresh. This module reads and validates each reporter's input; `tracks.py`
holds the stored form and the rules for which reading wins.
A window a reporter doesn't send keeps the known value until its reset time
passes, and then it's dropped. A window is never zero for lack of a reading.
"""

from datetime import datetime
from typing import Any

from usage.readings.tracks import (
    SOURCE_STATUS_LINE,
    SOURCE_STREAM,
    STORED_WINDOW_NAMES,
    WINDOW_NAMES,
    Window,
    is_plausible,
    merge_incoming,
    percent,
)
from usage.times import from_epoch

# The stream reports a fraction of the window (above 1 once over the limit);
# anything beyond this is garbage, not usage.
MAX_UTILIZATION = 5.0


def merge_rate_limits(
    state: dict[str, Any], rate_limits: object, now: datetime, source: str = SOURCE_STATUS_LINE
) -> dict[str, Any]:
    """The state with each window updated from a status line's `rate_limits` object.

    Args:
        state: The current state; its windows may be missing or malformed.
        rate_limits: The input's `rate_limits` value, which may be absent (None) or malformed.
        now: The current time (aware); windows that reset at or before it are dropped.
        source: Who reported it: "status_line" or "stream".

    Returns:
        A new state dict; `state` isn't changed.
    """
    sent = rate_limits if isinstance(rate_limits, dict) else {}
    incoming = {name: _read_sent(sent.get(name), name, now, source) for name in WINDOW_NAMES}
    return merge_incoming(state, incoming, now)


def merge_stream_windows(
    state: dict[str, Any],
    windows: object,
    now: datetime,
    source: str = SOURCE_STREAM,
    read_at: datetime | None = None,
) -> dict[str, Any]:
    """The state updated from the stream's or `claude /usage`'s windows.

    Args:
        state: The current state.
        windows: {"five_hour": {"utilization": fraction, "resets_at": epoch s}, ...}. A
            missing window is no reading, not zero; a bad entry is dropped.
        now: The current time (aware).
        source: Who reported it: "stream" or "claude /usage".
        read_at: When the reading was taken, if before `now` (a poll's start).

    Returns:
        A new state dict; `state` isn't changed.
    """
    sent = windows if isinstance(windows, dict) else {}
    incoming = {
        name: _read_stream(sent.get(name), name, read_at or now, source)
        for name in STORED_WINDOW_NAMES
    }
    return merge_incoming(state, incoming, now)


def _read_sent(value: object, name: str, now: datetime, source: str) -> Window | None:
    """A window from the status line's {"used_percentage", "resets_at": epoch s}, seen `now`."""
    if not isinstance(value, dict):
        return None
    used_pct = percent(value.get("used_percentage"))
    resets_at = from_epoch(value.get("resets_at"))
    if used_pct is None or not is_plausible(resets_at, name, now):
        return None
    return Window(used_pct, resets_at, now, now, source)


def _read_stream(value: object, name: str, now: datetime, source: str) -> Window | None:
    """A window from {"utilization": fraction, "resets_at": epoch s}, seen `now`."""
    if not isinstance(value, dict):
        return None
    utilization = percent(value.get("utilization"))
    resets_at = from_epoch(value.get("resets_at"))
    if (
        utilization is None
        or not 0 <= utilization <= MAX_UTILIZATION
        or not is_plausible(resets_at, name, now)
    ):
        return None
    return Window(round(utilization * 100, 1), resets_at, now, now, source)

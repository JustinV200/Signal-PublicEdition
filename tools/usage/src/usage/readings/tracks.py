"""The stored usage windows: their form, and which reading is a window's value.

Each window keeps two tracks, because a plan reset lowers usage mid-window and
only `claude /usage` (it asks the server) can tell that from a late reading:
- polled: the last good /usage reading. Only a poll changes it, up or down.
- reported: what the stream and the status line said, one reading. For the same
  window (reset times within SAME_WINDOW_TOLERANCE) the higher percentage is kept.
  Across reset times, the higher percentage is kept while there is a polled track
  (a plan reset can move the reset time, so it no longer tells old from new), else
  the later reset time, which is a newer window.
The window's value is the polled reading while it is trusted (POLL_TRUST), else
the two compared by the reported track's rule. Readings during trust are merged
as usual; only the one that loses a comparison is discarded, and a poll that
started before the stored one.

Stored form of a window: {"used_pct": 42.0, "resets_at": "<ISO local>",
"changed_at": "<ISO local>", "seen_at": "<ISO local>", "source": "status_line",
"stream" or "claude /usage", "polled": {...} or null, "reported": {...} or null}, or None.
The outer fields are the window's value at the last write; `polled` and `reported` hold the
same five fields per track. A window with neither key (an older file) is `reported`.
changed_at is when used_pct or resets_at last changed; seen_at is when a reporter last saw it
grow or confirmed it fresh (a status line re-send of a cached value doesn't count). A display
or guard can show how old the numbers really are.
"""

import math
from datetime import datetime, timedelta
from typing import Any, NamedTuple

from usage.times import parse_iso, to_iso

# The windows the go/pause guard judges, and everything stored (Fable week is only reported).
WINDOW_NAMES = ("five_hour", "seven_day")
STORED_WINDOW_NAMES = (*WINDOW_NAMES, "fable_week")
SOURCE_STATUS_LINE = "status_line"
SOURCE_STREAM = "stream"
SOURCE_CLI = "claude /usage"
# Reset times of one window could differ by rounding between responses; a new
# window resets hours (5 h) or days (7 d) later, far beyond this.
SAME_WINDOW_TOLERANCE = timedelta(minutes=5)
# How long a /usage reading outranks the reports, which may repeat values from before a plan
# reset. The console polls every 5 minutes, so this is three missed polls.
POLL_TRUST = timedelta(minutes=15)
# How far in the future a poll's time may be and still be trusted: small clock corrections are
# normal, but a clock set far back must not leave a poll trusted for longer.
POLL_SKEW = timedelta(minutes=1)
# A reset further out than the window's length can't be real; trusting one would pin a stale
# window as "live" long after it ended and hide usage behind a false go.
WINDOW_LENGTH = {
    "five_hour": timedelta(hours=5),
    "seven_day": timedelta(days=7),
    "fable_week": timedelta(days=7),
}


class Window(NamedTuple):
    """One usage window: percent used (0-100) and when it resets (aware)."""

    used_pct: float
    resets_at: datetime
    # When this value was first seen; None for a stored window from before changed_at existed.
    changed_at: datetime | None = None
    # When a reporter last saw it fresh; None reads as changed_at.
    seen_at: datetime | None = None
    source: str = SOURCE_STATUS_LINE


def merge_incoming(
    state: dict[str, Any], incoming: dict[str, Window | None], now: datetime
) -> dict[str, Any]:
    """The state with each incoming reading added to its track (`/usage`: polled)."""
    merged = dict(state)
    for name in STORED_WINDOW_NAMES:
        polled, reported = _read_tracks(state.get(name), name, now)
        new = live_window(incoming.get(name), name, now)
        if new and new.source == SOURCE_CLI:
            polled = _replace_polled(polled, new, now)
        else:
            reported = _newest(reported, new, now, by_value=polled is not None)
        merged[name] = _store_tracks(polled, reported, now)
    return merged


def current_window(raw: object, name: str, now: datetime) -> Window | None:
    """The value of a stored window at `now`; the only way to read it.

    Args:
        raw: The state file's window, in either form; may be missing or malformed.
        name: The window's name, which sets how far away its reset may be.
        now: The current time (aware).

    Returns:
        The window, or None when unknown (malformed or already reset).
    """
    return _pick_current(*_read_tracks(raw, name, now), now)


def live_window(window: Window | None, name: str, now: datetime) -> Window | None:
    """`window` if it hasn't reset and its reset time is plausible, else None (treated as absent).

    An implausible stored reset (far in the future, from older code or a hand edit) would
    otherwise beat every real reading through "later reset wins".
    """
    if window is None or window.resets_at <= now:
        return None
    return window if is_plausible(window.resets_at, name, now) else None


def is_plausible(resets_at: datetime | None, name: str, now: datetime) -> bool:
    """True when `resets_at` exists and is no later than one window length (plus slack) away."""
    return resets_at is not None and resets_at <= now + WINDOW_LENGTH[name] + SAME_WINDOW_TOLERANCE


def read_stored_window(value: object) -> Window | None:
    """A window from the state file's stored form, or None if it is missing or malformed."""
    if not isinstance(value, dict):
        return None
    used_pct = percent(value.get("used_pct"))
    resets_at = parse_iso(value.get("resets_at"))
    if used_pct is None or not resets_at:
        return None
    changed_at = parse_iso(value.get("changed_at"))
    source = value.get("source")
    return Window(
        used_pct,
        resets_at,
        changed_at,
        parse_iso(value.get("seen_at")) or changed_at,
        source if isinstance(source, str) and source else SOURCE_STATUS_LINE,
    )


def _read_tracks(raw: object, name: str, now: datetime) -> tuple[Window | None, Window | None]:
    """The stored window's live (polled, reported) readings."""
    if not isinstance(raw, dict):
        return None, None
    if "polled" in raw or "reported" in raw:
        polled, reported = (read_stored_window(raw.get(key)) for key in ("polled", "reported"))
    else:  # an older file: one reading, whatever its source
        polled, reported = None, read_stored_window(raw)
    return live_window(polled, name, now), live_window(reported, name, now)


def _pick_current(polled: Window | None, reported: Window | None, now: datetime) -> Window | None:
    if polled is None or reported is None:
        return polled or reported
    if polled.seen_at and -POLL_SKEW <= now - polled.seen_at <= POLL_TRUST:
        return polled
    # The higher value, whatever the reset times. Either track keeps it fresh; a tie takes the
    # later reset (it holds longer), then the newer source.
    same = _is_same_window(polled, reported)
    seen_at = max(filter(None, (polled.seen_at, reported.seen_at)), default=None)
    winner = max(
        reported,
        polled,
        key=lambda w: (w.used_pct, 0 if same else w.resets_at.timestamp(), w.seen_at == seen_at),
    )
    return winner._replace(seen_at=seen_at)


def _replace_polled(old: Window | None, new: Window, now: datetime) -> Window:
    # A poll that started earlier can finish last. The upper bound lets polls work again after
    # the clock is set back.
    if old and old.seen_at and new.seen_at < old.seen_at <= now + POLL_SKEW:
        return old
    if old and old.used_pct == new.used_pct and _is_same_window(old, new):
        return new._replace(changed_at=old.changed_at)
    return new


def _store_tracks(
    polled: Window | None, reported: Window | None, now: datetime
) -> dict[str, Any] | None:
    current = _pick_current(polled, reported, now)
    if current is None:
        return None
    return {
        **_to_stored(current, now),
        "polled": _to_stored(polled, now),
        "reported": _to_stored(reported, now),
    }


def _to_stored(window: Window | None, now: datetime) -> dict[str, Any] | None:
    if window is None:
        return None
    changed_at = window.changed_at or now
    return {
        "used_pct": window.used_pct,
        "resets_at": to_iso(window.resets_at),
        "changed_at": to_iso(changed_at),
        "seen_at": to_iso(window.seen_at or changed_at),
        "source": window.source,
    }


def _newest(
    known: Window | None, incoming: Window | None, now: datetime, by_value: bool
) -> Window | None:
    if incoming is None:
        return known
    if known is None:
        return incoming
    if by_value or _is_same_window(known, incoming):
        return _higher(known, incoming, now)
    return incoming if incoming.resets_at > known.resets_at else known


def _higher(known: Window, incoming: Window, now: datetime) -> Window:
    """The reading with the higher value; seen_at moves only on fresh news."""
    known_seen = known.seen_at or known.changed_at or now
    raised = incoming.used_pct > known.used_pct
    # A tie keeps the known reading's source, and with it its changed_at, unless the incoming
    # one has a later reset time and so holds longer.
    tied_later = (
        incoming.used_pct == known.used_pct
        and incoming.resets_at > known.resets_at
        and not _is_same_window(known, incoming)
    )
    winner = incoming if raised or tied_later else known
    # A stream or /usage reading is always fresh; a status line re-sends cached values, so
    # only a raised value counts as fresh news.
    is_fresh = incoming.source != SOURCE_STATUS_LINE or raised
    seen_at = max(known_seen, now) if is_fresh else known_seen
    return winner._replace(seen_at=seen_at)


def _is_same_window(first: Window, second: Window) -> bool:
    return abs(first.resets_at - second.resets_at) <= SAME_WINDOW_TOLERANCE


def percent(value: object) -> float | None:
    """`value` as a float if it is a finite number, else None."""
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)

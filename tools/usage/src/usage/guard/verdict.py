"""`usage check`: should new agents start? One owner for the freshness, cost and override rules.

The sessions guard (`create_manager`) and the scheduler guard both run
`usage check --json` instead of reading the state file themselves. `decide` is
pure; `check_usage` reads the state, optionally polls `claude /usage` for a reading, and
decides.
"""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

from usage.error_log import log_error
from usage.guard.settings import GuardSettings
from usage.paths import ERROR_LOG
from usage.readings import (
    WINDOW_NAMES,
    Window,
    cost_today,
    current_window,
    poll_failure_note,
    read_stored_window,
    run_poll,
)
from usage.store import StateLockTimeoutError, read_state
from usage.times import parse_iso, to_iso

# A reading's time a little ahead of this PC's clock is just clock drift.
CLOCK_SKEW_TOLERANCE = timedelta(minutes=5)
WINDOW_LABELS = {"five_hour": "5-hour", "seven_day": "weekly"}
SOURCE_WORDS = {
    "status_line": "the status line",
    "stream": "the agent stream",
    "claude /usage": "the /usage poll",
}
OVERRIDE_WORDS = (
    "To go on without a reading, open the console's Usage page > Settings and set "
    '"Pause new agents when there\'s no fresh usage reading" to no, or run: '
    "setup config usage --set guard.pause_when_unknown=no"
)


class Limits(NamedTuple):
    """The percentage (1-100) at or over which a window pauses new agents."""

    five_hour_pct: int = 90
    seven_day_pct: int = 90


def check_usage(
    state_file: Path, settings: GuardSettings, limits: Limits, now: datetime, refresh: bool
) -> dict[str, Any]:
    """The verdict for the state file, polling `claude /usage` first when `refresh` can help.

    Polls when a window is over its limit (a plan reset may have lowered it) or the newest
    reading is older than `poll_minutes`, at most once per `poll_minutes`. A poll that can't
    update the state file is logged and skipped: the check still answers.

    Raises:
        OSError: The state file exists but couldn't be read.
    """
    result = decide(read_state(state_file), settings, limits, now)
    interval = timedelta(minutes=settings.poll_minutes)
    if not (refresh and _poll_could_help(result, interval, now)):
        return result
    try:
        if not run_poll(state_file, settings.claude_path, now, interval):
            return result
    except (StateLockTimeoutError, OSError) as error:
        log_error(ERROR_LOG, "poll", error)
        return result
    return decide(read_state(state_file), settings, limits, now)


def decide(
    state: dict[str, Any], settings: GuardSettings, limits: Limits, now: datetime
) -> dict[str, Any]:
    """The `usage check --json` object for `state` (pure; see the README for its shape)."""
    windows = {
        name: _view(state.get(name), name, settings.fresh_minutes, now) for name in WINDOW_NAMES
    }
    # Fable's week is reported but never judged: the guard covers the other two windows.
    fable = _view(state.get("fable_week"), "fable_week", settings.fresh_minutes, now)
    last = _last_reading(state)
    today = cost_today(state, now)
    over = _over_limit(windows, limits, now)
    if over:
        code, reason = "over_limit", over
    elif _has_fresh_reading(windows.values()):
        # A window the latest fresh reading doesn't carry is no reading, not a block.
        code, reason = "ok", ""
    elif settings.pause_when_unknown:
        code, reason = "unknown", _unknown_reason(last, state, now)
    else:
        code, reason = _cost_verdict(settings.daily_cost_usd, today)
    return {
        "verdict": "go" if code == "ok" else "pause",
        "code": code,
        "reason": reason,
        "windows": {
            **{name: _public(view) for name, view in windows.items()},
            "fable_week": _public(fable),
        },
        "last_reading": _public_last(last),
        "cost_today_usd": today,
        "guard": {
            "pause_when_unknown": settings.pause_when_unknown,
            "daily_cost_usd": settings.daily_cost_usd,
            "fresh_minutes": settings.fresh_minutes,
            "settings_problem": settings.settings_problem,
        },
        "cli_poll": _public_poll(state),
    }


def _over_limit(windows: dict[str, Any], limits: Limits, now: datetime) -> str | None:
    """The reason for the first window at or over its limit (fresh or not), else None."""
    limit_by_window = {"five_hour": limits.five_hour_pct, "seven_day": limits.seven_day_pct}
    for name in WINDOW_NAMES:
        view = windows[name]
        if view and view["used_pct"] >= limit_by_window[name]:
            return _over_limit_reason(name, view, limit_by_window[name], now)
    return None


def _cost_verdict(budget: float, today: float) -> tuple[str, str]:
    if budget > 0 and today >= budget:
        return "cost", (
            f"No fresh usage reading, and today's agent cost is ${today:.2f} (budget "
            f"${budget:g}). Raise the budget in the Usage page > Settings, or wait for a reading."
        )
    if budget > 0:
        return "ok", f"No fresh usage reading; pacing by cost: ${today:.2f} of ${budget:g} today."
    return "ok", f"No fresh usage reading; no cost limit is set (today's agent cost: ${today:.2f})."


def _over_limit_reason(name: str, view: dict[str, Any], limit: int, now: datetime) -> str:
    text = (
        f"{WINDOW_LABELS[name]} usage is {view['used_pct']:g}% (limit {limit}%), "
        f"resetting {_clock(view['resets_at'], now)}"
    )
    if view["is_fresh"]:
        return text
    if view["age_minutes"] is None:
        return f"{text} (reading of unknown age)"
    return f"{text} (reading {_age_words(view['age_minutes'])} old)"


def _unknown_reason(last: dict[str, Any] | None, state: dict[str, Any], now: datetime) -> str:
    if last is None:
        newest = "No usage reading yet"
    else:
        at = last["at"]
        source = SOURCE_WORDS.get(last["source"], last["source"])
        newest = (
            f"No fresh usage reading: the newest is from {at:%a %d %b %H:%M} "
            f"({_age_words(max(0, (now - at) // timedelta(minutes=1)))} ago), from {source}"
        )
    text = f"{newest}. New managers and scheduled agent runs are paused. {OVERRIDE_WORDS}"
    note = poll_failure_note(state)
    return f"{text} {note}" if note else text


def _view(raw: object, name: str, fresh_minutes: int, now: datetime) -> dict[str, Any] | None:
    """One window as the check sees it, or None when unknown (malformed or already reset)."""
    window = current_window(raw, name, now)
    if window is None:
        return None
    seen_at = window.seen_at
    if seen_at is None:
        return _window_view(window, None, None, False)
    ahead = seen_at - now
    if ahead > CLOCK_SKEW_TOLERANCE:  # the reading's time is ahead of this PC's clock
        return _window_view(window, seen_at, 0, False)
    age = max(timedelta(0), now - seen_at)
    age_minutes = int(age // timedelta(minutes=1))
    return _window_view(window, seen_at, age_minutes, age <= timedelta(minutes=fresh_minutes))


def _window_view(
    window: Window, seen_at: datetime | None, age_minutes: int | None, is_fresh: bool
) -> dict[str, Any]:
    return {
        "used_pct": window.used_pct,
        "resets_at": window.resets_at,
        "seen_at": seen_at,
        "source": window.source,
        "age_minutes": age_minutes,
        "is_fresh": is_fresh,
    }


def _public(view: dict[str, Any] | None) -> dict[str, Any] | None:
    if view is None:
        return None
    return {
        **view,
        "resets_at": to_iso(view["resets_at"]),
        "seen_at": to_iso(view["seen_at"]) if view["seen_at"] else None,
    }


def _last_reading(state: dict[str, Any]) -> dict[str, Any] | None:
    """The newest stored window, even one already reset: {"window", "at", "source"}."""
    fallback = parse_iso(state.get("updated_at"))
    best = None
    for name in WINDOW_NAMES:
        window = read_stored_window(state.get(name))
        at = window and (window.seen_at or window.changed_at or fallback)
        if window and at and (best is None or at > best["at"]):
            best = {"window": name, "at": at, "source": window.source}
    return best


def _public_last(last: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if last is None else {**last, "at": to_iso(last["at"])}


def _public_poll(state: dict[str, Any]) -> dict[str, Any]:
    """The /usage poll's last start and last failure, with the words for it (None when fine)."""
    return {
        "polled_at": state.get("cli_poll_at"),
        "error": state.get("cli_error"),
        "error_at": state.get("cli_error_at"),
        "note": poll_failure_note(state),
    }


def _poll_could_help(result: dict[str, Any], interval: timedelta, now: datetime) -> bool:
    """True when a window is over its limit or the newest reading is older than `interval`."""
    if result["code"] == "over_limit":
        return True
    last = result["last_reading"]
    return last is None or now - parse_iso(last["at"]) > interval


def _has_fresh_reading(views: Any) -> bool:
    """True when any window was seen within the staleness limit."""
    return any(view and view["is_fresh"] for view in views)


def _clock(moment: datetime, now: datetime) -> str:
    """`18:00` for today, else `Thu 18:00`."""
    return f"{moment:%H:%M}" if moment.date() == now.date() else f"{moment:%a %H:%M}"


def _age_words(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} min"
    if minutes < 48 * 60:
        return f"{minutes // 60} h"
    return f"{minutes // (24 * 60)} days"

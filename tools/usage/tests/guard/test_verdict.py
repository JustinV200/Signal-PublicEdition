"""Tests for `decide`: the pause/go rules, in words, from a stored state."""

from datetime import timedelta

import pytest

from usage.guard import GuardSettings, Limits, decide
from usage.times import local_now, to_iso

NOW = local_now().replace(microsecond=0)


def _window(pct, seen_ago_min, resets_in_h=3, source="stream"):
    seen = to_iso(NOW - timedelta(minutes=seen_ago_min))
    return {
        "used_pct": pct,
        "resets_at": to_iso(NOW + timedelta(hours=resets_in_h)),
        "changed_at": seen,
        "seen_at": seen,
        "source": source,
    }


def _state(five=None, week=None, cost=0.0):
    return {"five_hour": five, "seven_day": week, "cost_by_day": {NOW.date().isoformat(): cost}}


PAUSE = GuardSettings()
COST = GuardSettings(pause_when_unknown=False, daily_cost_usd=150.0)


@pytest.mark.parametrize(
    ("state", "settings", "verdict", "code"),
    [
        (_state(_window(40, 3), _window(30, 3)), PAUSE, "go", "ok"),
        (_state(_window(93, 3), _window(30, 3)), PAUSE, "pause", "over_limit"),
        # Stale but its window hasn't reset: usage only grows, so still over.
        (_state(_window(30, 3), _window(95, 120)), PAUSE, "pause", "over_limit"),
        (_state(_window(30, 120), _window(30, 120)), PAUSE, "pause", "unknown"),
        (_state(_window(30, 120), _window(30, 120), cost=152.1), COST, "pause", "cost"),
        (_state(_window(30, 120), _window(30, 120), cost=12.34), COST, "go", "ok"),
        ({}, PAUSE, "pause", "unknown"),
        # Only one window in the latest fresh reading: the absent one doesn't block...
        (_state(None, _window(30, 3)), PAUSE, "go", "ok"),
        (_state(_window(30, 120), _window(30, 3)), PAUSE, "go", "ok"),
        # ...unless its stored value is over the limit and it hasn't reset.
        (_state(_window(95, 120), _window(30, 3)), PAUSE, "pause", "over_limit"),
        # A seen_at 10 minutes ahead of the clock is not fresh; 2 minutes ahead is.
        (_state(_window(30, -10), _window(30, -10)), PAUSE, "pause", "unknown"),
        (_state(_window(30, -2), _window(30, -2)), PAUSE, "go", "ok"),
    ],
)
def test_decide(state, settings, verdict, code):
    result = decide(state, settings, Limits(), NOW)
    assert (result["verdict"], result["code"]) == (verdict, code)
    assert bool(result["reason"]) is (code != "ok" or settings is COST)


def test_unknown_reason_names_age_source_and_override():
    state = _state(None, _window(53, 60 * 24 * 5, resets_in_h=1, source="status_line"))
    state["cli_error"] = "claude not found"
    state["cli_error_at"] = to_iso(NOW)
    reason = decide(state, PAUSE, Limits(), NOW)["reason"]
    assert "5 days ago" in reason
    assert "the status line" in reason
    assert "guard.pause_when_unknown=no" in reason
    assert "poll failed at" in reason

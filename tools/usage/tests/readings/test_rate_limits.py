"""Tests for merging the status line's rate_limits into the stored usage windows."""

from datetime import timedelta

import pytest

from usage.guard import GuardSettings, Limits, decide
from usage.readings import merge_rate_limits, merge_stream_windows
from usage.times import local_now, to_iso


def _sent(used_pct, resets_at):
    return {"used_percentage": used_pct, "resets_at": resets_at.timestamp()}


def _shown(window):
    """The window's value as stored, without the tracks behind it."""
    return {key: value for key, value in window.items() if key not in ("polled", "reported")}


def test_missing_window_keeps_known_value_until_it_resets():
    now = local_now().replace(microsecond=0)
    known = {
        "five_hour": {"used_pct": 42.0, "resets_at": to_iso(now + timedelta(hours=2))},
        "seven_day": {"used_pct": 18.0, "resets_at": to_iso(now - timedelta(seconds=1))},
    }
    # This session sends neither window: five_hour is kept, the expired seven_day is dropped.
    merged = merge_rate_limits(known, {}, now)
    assert _shown(merged["five_hour"]) == {
        **known["five_hour"],
        "changed_at": to_iso(now),
        "seen_at": to_iso(now),
        "source": "status_line",
    }
    assert merged["seven_day"] is None
    # No rate_limits at all (not a subscriber, or before the first response) behaves the same.
    assert merge_rate_limits(known, None, now)["five_hour"] == merged["five_hour"]


def test_stale_session_cannot_lower_usage_and_a_new_window_replaces_it():
    now = local_now().replace(microsecond=0)
    resets = now + timedelta(hours=2)
    state = merge_rate_limits({}, {"five_hour": _sent(42, resets)}, now)
    # An idle session re-sends its older, lower value for the same window: ignored.
    state = merge_rate_limits(state, {"five_hour": _sent(30, resets)}, now)
    assert state["five_hour"]["used_pct"] == 42.0
    # A later reset time is a newer window, even with a lower percentage.
    next_resets = resets + timedelta(hours=3)
    state = merge_rate_limits(state, {"five_hour": _sent(3, next_resets)}, now)
    assert _shown(state["five_hour"]) == {
        "used_pct": 3.0,
        "resets_at": to_iso(next_resets),
        "changed_at": to_iso(now),
        "seen_at": to_iso(now),
        "source": "status_line",
    }


def _stream(utilization, resets_at):
    return {"five_hour": {"utilization": utilization, "resets_at": resets_at.timestamp()}}


@pytest.mark.parametrize(
    ("second", "expect_pct", "expect_source", "seen_later"),
    [
        ("stream_lower", 42.0, "status_line", True),  # max kept, fresh news bumps seen_at
        ("status_resend", 42.0, "status_line", False),  # a cached re-send isn't fresh
        ("status_higher", 50.0, "status_line", True),
        ("stream_higher", 55.0, "stream", True),
        ("later_reset", 3.0, "stream", True),
        ("out_of_range", 42.0, "status_line", False),  # dropped, nothing changes
        ("stored_far_future", 95.0, "stream", True),  # a bogus stored reset is replaced
        ("far_future_reset", 42.0, "status_line", False),  # a reset past 5 h is bogus: dropped
    ],
)
def test_stream_and_status_line_merge(second, expect_pct, expect_source, seen_later):
    start = local_now().replace(microsecond=0)
    resets = start + timedelta(hours=2)
    state = merge_rate_limits({}, {"five_hour": _sent(42, resets)}, start)
    if second == "stored_far_future":
        state["five_hour"] = {
            "used_pct": 10.0,
            "resets_at": to_iso(start + timedelta(days=30000)),
            "changed_at": to_iso(start),
        }
    later = start + timedelta(minutes=10)
    state = {
        "stream_lower": lambda: merge_stream_windows(state, _stream(0.30, resets), later),
        "status_resend": lambda: merge_rate_limits(state, {"five_hour": _sent(42, resets)}, later),
        "status_higher": lambda: merge_rate_limits(state, {"five_hour": _sent(50, resets)}, later),
        "stream_higher": lambda: merge_stream_windows(state, _stream(0.55, resets), later),
        "later_reset": lambda: merge_stream_windows(
            state, _stream(0.03, resets + timedelta(hours=2)), later
        ),
        "out_of_range": lambda: merge_stream_windows(state, _stream(9.0, resets), later),
        "stored_far_future": lambda: merge_stream_windows(state, _stream(0.95, resets), later),
        "far_future_reset": lambda: merge_stream_windows(
            state, _stream(0.01, start + timedelta(days=30)), later
        ),
    }[second]()
    window = state["five_hour"]
    assert (window["used_pct"], window["source"]) == (expect_pct, expect_source)
    assert window["seen_at"] == to_iso(later if seen_later else start)


@pytest.mark.parametrize(
    ("steps", "expected"),
    [
        # A plan reset: the poll says 0 and idle sessions keep re-sending 100.
        (
            [(0, "stream", 100), (1, "usage", 0), (2, "stream", 100), (3, "status", 100)],
            [(3, 0)],
        ),
        ([(0, "usage", 0), (6, "usage", 91)], [(6, 91)]),  # polls see a climb
        # Polls stop: a climb reported during trust still pauses once the trust ends.
        ([(0, "usage", 80), (14, "stream", 95)], [(14, 80), (17, 95), (600, 95)]),
        ([(0, "usage", 0), (17, "stream", 100), (20, "usage", 2)], [(20, 2)]),  # a false pause
        # The poll's reset time is an hour earlier than the stale report's.
        ([(0, "stream", 100), (1, "usage_earlier", 0)], [(1, 0)]),
        # Once polled, a later reset time no longer lets a lower reading win.
        ([(0, "stream", 30), (1, "usage_earlier", 95), (16, "stream", 30)], [(17, 95)]),
        ([(0, "stream", 30), (1, "usage_earlier", 0), (2, "stream_earlier", 95)], [(20, 95)]),
        # A poll that started at 1 min but finished after the one from 5 min changes nothing.
        ([(5, "usage", 95), (1, "usage", 10)], [(6, 95), (600, 95)]),
    ],
)
def test_poll_and_report_tracks(steps, expected):
    start = local_now().replace(microsecond=0)
    resets = start + timedelta(days=3)
    state = {}
    for minutes, source, pct in steps:
        now = start + timedelta(minutes=minutes)
        at = resets - timedelta(hours=1) if source.endswith("_earlier") else resets
        windows = {"seven_day": {"utilization": pct / 100, "resets_at": at.timestamp()}}
        if source == "status":
            state = merge_rate_limits(state, {"seven_day": _sent(pct, at)}, now)
        elif source.startswith("stream"):
            state = merge_stream_windows(state, windows, now)
        else:
            # The late finisher is merged after the newer poll, stamped with its own start.
            done = max(now, start + timedelta(minutes=max(step[0] for step in steps[:2])))
            state = merge_stream_windows(state, windows, done, "claude /usage", read_at=now)
    for minutes, pct in expected:
        for pause_when_unknown in (True, False):
            settings = GuardSettings(pause_when_unknown=pause_when_unknown)
            result = decide(state, settings, Limits(), start + timedelta(minutes=minutes))
            assert result["windows"]["seven_day"]["used_pct"] == pct
            assert (result["code"] == "over_limit") is (pct >= 90)


def test_an_older_files_window_counts_as_reported_whatever_its_source():
    now = local_now().replace(microsecond=0)
    resets = now + timedelta(hours=2)
    old = {"used_pct": 60.0, "resets_at": to_iso(resets), "source": "claude /usage"}
    state = merge_stream_windows({"five_hour": old}, _stream(0.30, resets), now)
    # Not trusted as a poll (the lower report would be shown if it were replaced): higher wins.
    assert (state["five_hour"]["used_pct"], state["five_hour"]["polled"]) == (60.0, None)

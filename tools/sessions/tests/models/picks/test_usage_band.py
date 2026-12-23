"""band(): plenty, low or used up, from the usage check's windows, the limits and the cap."""

import time
from datetime import UTC, datetime, timedelta

import pytest

from claude_sessions.models.picks.usage_band import UNKNOWN_WORDS, Band, band

NOW = datetime(2027, 1, 20, 12, 0, tzinfo=UTC)  # A Wednesday.
LIMITS = {"five_hour": 90, "seven_day": 90}


def window(used: float, resets_in=timedelta(days=1), is_fresh=True) -> dict:
    return {"used_pct": used, "resets_at": (NOW + resets_in).isoformat(), "is_fresh": is_fresh}


@pytest.mark.parametrize(
    ("used", "expected"), [(69, Band.PLENTY), (70, Band.LOW), (89, Band.LOW), (90, Band.USED_UP)]
)
def test_thresholds(used, expected) -> None:
    level, words = band({"five_hour": window(1), "seven_day": window(used)}, LIMITS, None, NOW)

    assert level is expected
    if expected is not Band.PLENTY:
        reset = (NOW + timedelta(days=1)).astimezone()  # Shown on this PC's clock.
        assert words == f"Claude weekly {used}% used, resets {reset:%a %H:%M}"


@pytest.mark.parametrize(
    ("name", "soon"), [("five_hour", timedelta(minutes=30)), ("seven_day", timedelta(hours=12))]
)
def test_near_reset_is_plenty(name, soon) -> None:
    assert band({name: window(80, soon)}, LIMITS, None, NOW)[0] is Band.PLENTY
    assert band({name: window(80, soon + timedelta(minutes=1))}, LIMITS, None, NOW)[0] is Band.LOW
    assert band({name: window(95, soon)}, LIMITS, None, NOW)[0] is Band.USED_UP


@pytest.mark.parametrize(
    ("used", "cap", "expected"),
    [
        (60, 50, Band.USED_UP),
        (35, 50, Band.LOW),
        (95, 100, Band.LOW),
        (99, "none", Band.PLENTY),
        (100, "none", Band.USED_UP),
    ],
)
def test_cap_and_no_cap_beat_defaults(used, cap, expected) -> None:
    assert band({"seven_day": window(used)}, LIMITS, cap, NOW)[0] is expected


def test_without_a_fresh_reading_usage_is_unknown_unless_over_a_limit() -> None:
    unknown = (Band.PLENTY, UNKNOWN_WORDS)

    assert band({}, LIMITS, None, NOW) == unknown
    assert band({"five_hour": None, "seven_day": "junk"}, LIMITS, None, NOW) == unknown
    assert band({"seven_day": window(80, is_fresh=False)}, LIMITS, None, NOW) == unknown
    assert band({"seven_day": window(95, is_fresh=False)}, LIMITS, None, NOW)[0] is Band.USED_UP


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="the zone can't be set on Windows")
def test_the_reset_shows_the_zones_clock_at_the_reset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        # Saturday before the clocks go forward; the reset is on Monday, after.
        now = datetime(2027, 3, 13, 17, 0, tzinfo=UTC).astimezone()
        reset = datetime(2027, 3, 15, 16, 0, tzinfo=UTC)
        week = {"used_pct": 75, "resets_at": reset.isoformat(), "is_fresh": True}

        words = band({"seven_day": week}, LIMITS, None, now)[1]

        assert words.endswith("resets Mon 12:00")
    finally:
        monkeypatch.undo()
        time.tzset()

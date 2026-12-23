"""Tests for parsing `claude -p "/usage"` output into windows."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from usage.readings.usage_text import parse_usage, parse_usage_text

SAMPLE = (Path(__file__).parents[1] / "fixtures" / "usage-cli-sample.txt").read_text("utf-8")
NOW = datetime(2026, 1, 7, 2, 41, tzinfo=UTC)
ZONE = ZoneInfo("UTC")
SESSION_LINE = "Current session: 41% used · resets 3am (UTC)\n"


def _epoch(*when: int) -> int:
    return int(datetime(*when, tzinfo=ZONE).timestamp())


def _next_3am() -> int:
    local = NOW.astimezone(ZONE)
    moment = local.replace(hour=3, minute=0, second=0, microsecond=0)
    return int((moment if moment > local else moment + timedelta(days=1)).timestamp())


def test_parse_sample_and_session_line():
    windows = parse_usage_text(SAMPLE, NOW)
    assert windows == {
        "seven_day": {"utilization": 0.40, "resets_at": _epoch(2026, 1, 10, 9)},
        "fable_week": {"utilization": 0.10, "resets_at": _epoch(2026, 1, 10, 9)},
    }
    # No date: the next 3am in the zone.
    with_session = parse_usage_text(SESSION_LINE + SAMPLE, NOW)
    assert with_session["five_hour"] == {"utilization": 0.41, "resets_at": _next_3am()}


@pytest.mark.parametrize(
    "text",
    [
        "Something else entirely",
        "",
        "Current week (all models): 40% used · resets someday",  # unreadable reset: skipped
        "Current week (Opus): 5% used · resets Jan 10, 9am (UTC)",  # not tracked
    ],
)
def test_parse_garbage_raises(text):
    with pytest.raises(ValueError, match="no known usage line"):
        parse_usage_text(text, NOW)


def test_five_hour_wording_outside_parens_and_skipped_lines():
    text = (
        "Current 5-hour session: 12% used · resets 3am (UTC)\n"
        "Current week (all models): 5% used · resets Jan 10, 9am (UTC)\n"
        "Current week (Fable): 5% used · resets someday\n"
    )
    windows, skipped = parse_usage(text, NOW)
    assert windows["five_hour"]["utilization"] == 0.12
    assert skipped == ["Current week (Fable): 5% used · resets someday"]


def test_unloadable_zone_falls_back_to_local_time_unshifted():
    text = "Current week (all models): 5% used · resets Jan 10, 9am (Not/AZone)"
    resets_at = parse_usage_text(text, NOW)["seven_day"]["resets_at"]
    assert resets_at == int(datetime(2026, 1, 10, 9, tzinfo=NOW.astimezone().tzinfo).timestamp())

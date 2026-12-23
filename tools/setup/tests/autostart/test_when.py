"""when.py: read a task's `when` from raw triggers, and check a `--when` edit against it."""

from datetime import UTC, datetime

import pytest

from signal_setup.autostart.scheduler import AutostartRefused
from signal_setup.autostart.when import parse_when, when_from_timer_file, when_from_windows

DAILY, INTERVAL = {"kind": "daily"}, {"kind": "interval"}
LOGON, OTHER = {"kind": "logon"}, {"kind": "other"}


@pytest.mark.parametrize(
    ("text", "current", "expected"),
    [
        # An accepted edit expects the result; a refused one expects its words (a str).
        ("07:00", DAILY, ("daily", ["07:00"])),
        ("19:00, 07:00", DAILY, ("daily", ["07:00", "19:00"])),
        ("10min", INTERVAL, ("interval", 10)),
        ("1440min", INTERVAL, ("interval", 1440)),
        ("7:00", DAILY, "runs daily"),
        ("24:00", DAILY, "runs daily"),
        ("0٧:00", DAILY, "runs daily"),  # an Arabic-Indic digit isn't a time
        ("01:00,02:00,03:00,04:00,05:00,06:00,07:00", DAILY, "runs daily"),
        ("07:00,07:00", DAILY, "runs daily"),
        ("4min", INTERVAL, "repeats"),
        ("1441min", INTERVAL, "repeats"),
        ("10", INTERVAL, "repeats"),
        ("07:00", LOGON, "no time to change"),
        ("10min", OTHER, "isn't one setup can change"),
        ("10min", None, "isn't one setup can change"),
    ],
)
def test_parse_when(text, current, expected):
    if isinstance(expected, str):
        with pytest.raises(AutostartRefused, match=expected):
            parse_when(text, current)
    else:
        assert parse_when(text, current) == expected


def _daily(start: str) -> dict:
    return {"type": 2, "start": start, "every": "", "days": 1}


def test_when_from_windows():
    # An aware time converts to local; build the expectation the same way for any zone.
    local = datetime(2026, 1, 1, 12, 30, tzinfo=UTC).astimezone().strftime("%H:%M")
    interval = {"type": 1, "start": "2026-01-01T00:00:00", "every": "PT1H30M", "days": None}
    assert when_from_windows([_daily("2026-01-01T07:00:00")]) == {
        "kind": "daily",
        "times": ["07:00"],
    }
    assert when_from_windows([_daily("2026-01-01T12:30:00Z")])["times"] == [local]
    three = [_daily(f"2026-01-01T{h}:00:00") for h in ("19", "07", "12")]
    assert when_from_windows(three)["times"] == ["07:00", "12:00", "19:00"]
    assert when_from_windows([interval]) == {"kind": "interval", "minutes": 90}
    assert when_from_windows([{**interval, "every": "PT10M"}])["minutes"] == 10
    assert when_from_windows([{"type": 9}]) == LOGON
    assert when_from_windows([{"type": 9}, _daily("2026-01-01T07:00:00")]) == OTHER


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (None, LOGON),
        (
            "[Timer]\nOnUnitActiveSec=10min\nOnStartupSec=1min\n",
            {"kind": "interval", "minutes": 10},
        ),
        (
            "[Timer]\nOnCalendar=*-*-* 19:00:00\nOnCalendar=*-*-* 07:00\n",
            {"kind": "daily", "times": ["07:00", "19:00"]},
        ),
        ("[Timer]\nOnCalendar=Mon *-*-* 07:00\n", OTHER),
    ],
)
def test_when_from_timer_file(text, expected):
    assert when_from_timer_file(text) == expected

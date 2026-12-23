"""Tests for the usage line: a reset window reads as unknown, stale agents don't count."""

import json
from datetime import datetime, timedelta

import pytest

from signal_tasks import NO_USAGE, LastReading, SessionUsage, read_usage

NOW = datetime(2026, 10, 20, 12, 0).astimezone()


def test_read_usage_drops_reset_windows_and_stale_agents(tmp_path) -> None:
    path = tmp_path / "usage.json"
    fresh, stale = NOW - timedelta(minutes=5), NOW - timedelta(hours=3)
    payload = {
        "five_hour": {"used_pct": 42.0, "resets_at": (NOW - timedelta(minutes=1)).isoformat()},
        "seven_day": {"used_pct": 18.0, "resets_at": (NOW + timedelta(days=2)).isoformat()},
        "sessions": {
            "s1": {"agents": [{"seen_at": fresh.isoformat()}, {"seen_at": stale.isoformat()}]},
            "s2": {"agents": [{"seen_at": fresh.isoformat()}]},
        },
        "updated_at": fresh.isoformat(),
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    usage = read_usage(path, NOW)
    assert usage is not None and usage.five_hour is None
    assert usage.seven_day is not None and usage.seven_day.used_pct == 18.0
    assert (usage.agents, usage.updated_at) == (2, fresh)
    path.write_text("{not json", encoding="utf-8")
    assert read_usage(path, NOW) is None  # keep the last copy
    assert read_usage(tmp_path / "missing.json", NOW) == NO_USAGE


def test_read_usage_keeps_changed_at_and_sessions(tmp_path) -> None:
    path = tmp_path / "usage.json"
    fresh, stale = NOW - timedelta(minutes=5), NOW - timedelta(hours=3)
    payload = {
        "five_hour": {
            "used_pct": 42.0,
            "resets_at": (NOW + timedelta(hours=1)).isoformat(),
            "changed_at": fresh.isoformat(),
        },
        "fable_week": {
            "used_pct": 8.0,
            "resets_at": (NOW + timedelta(days=2)).isoformat(),
            "seen_at": fresh.isoformat(),
            "source": "claude /usage",
        },
        "sessions": {
            "s1": {"agents": [{"seen_at": fresh.isoformat()}], "updated_at": fresh.isoformat()},
            "s2": {"agents": [{"seen_at": stale.isoformat()}]},
        },
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    usage = read_usage(path, NOW)
    assert usage is not None and usage.five_hour is not None
    assert usage.five_hour.changed_at == fresh
    fable = usage.fable_week
    assert fable is not None and (fable.seen_at, fable.source) == (fresh, "claude /usage")
    assert usage.sessions == {"s1": SessionUsage(1, fresh)}  # s2 has only stale agents
    assert NO_USAGE.sessions == {}


_OLD, _NEWER = NOW - timedelta(days=5), NOW - timedelta(days=3)


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        # Both expired: the newer changed_at wins and the expired window is kept.
        (
            {
                "five_hour": {
                    "used_pct": 10,
                    "resets_at": _OLD.isoformat(),
                    "changed_at": _OLD.isoformat(),
                },
                "seven_day": {
                    "used_pct": 53,
                    "resets_at": _NEWER.isoformat(),
                    "changed_at": _NEWER.isoformat(),
                },
            },
            LastReading("seven_day", 53.0, _NEWER, "status_line"),
        ),
        # seen_at beats changed_at, and a stored source is kept.
        (
            {"five_hour": {"used_pct": 7, "seen_at": _NEWER.isoformat(), "source": "stream"}},
            LastReading("five_hour", 7.0, _NEWER, "stream"),
        ),
        # No window time: the file's updated_at stands in.
        (
            {"seven_day": {"used_pct": 1}, "updated_at": _OLD.isoformat()},
            LastReading("seven_day", 1.0, _OLD, "status_line"),
        ),
        ({"five_hour": {"used_pct": "x"}, "seven_day": None}, None),
    ],
)
def test_last_reading(tmp_path, payload, expected) -> None:
    path = tmp_path / "usage.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    usage = read_usage(path, NOW)
    assert usage is not None and usage.last_reading == expected

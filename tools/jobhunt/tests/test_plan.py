"""Tests for run-time planning and the next-run search."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

from jobhunt_tool.schedule import gap_warnings, next_run, plan_times
from jobhunt_tool.settings import DEFAULTS

TZ = timezone(timedelta(hours=-5))
FRIDAY_21 = datetime(2026, 12, 18, 21, 0, tzinfo=TZ)  # 2026-12-18 is a Friday


def _settings(**schedule):
    return replace(DEFAULTS, schedule=replace(DEFAULTS.schedule, **schedule))


def test_plan_and_next_run():
    weekdays = _settings(days=("mon", "tue", "wed", "thu", "fri"))
    assert next_run(weekdays, FRIDAY_21) == datetime(2026, 12, 21, 9, 0, tzinfo=TZ)
    assert next_run(weekdays, FRIDAY_21, only="14:00") == datetime(2026, 12, 21, 14, 0, tzinfo=TZ)

    every = _settings(mode="every")
    assert plan_times(every.schedule) == ["09:00", "12:00", "15:00", "18:00", "21:00"]
    assert gap_warnings(_settings(mode="every", every_hours=2).schedule)

    paused = replace(DEFAULTS, pause=replace(DEFAULTS.pause, paused=True))
    assert next_run(paused, FRIDAY_21) is None
    later = replace(DEFAULTS, pause=replace(DEFAULTS.pause, until=date(2026, 12, 24)))
    assert next_run(later, FRIDAY_21) == datetime(2026, 12, 24, 9, 0, tzinfo=TZ)

"""The time trigger's next_runs and describe, across every schedule and a DST change."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from signal_scheduler.triggers.time import describe, next_runs

NEW_YORK = ZoneInfo("America/New_York")
FRIDAY_NOON = datetime(2027, 1, 29, 12, 0, tzinfo=NEW_YORK)


def _time(**fields) -> dict:
    return {"kind": "time", **fields}


@pytest.mark.parametrize(
    ("spec", "after", "words", "runs"),
    [
        pytest.param(
            _time(schedule="once", at="2027-02-01T09:00"),
            FRIDAY_NOON,
            "Once on Mon 1 Feb 2027, 9:00 AM",
            ["2027-02-01 09:00"],
            id="once",
        ),
        pytest.param(
            _time(schedule="once", at="2027-01-01T09:00"),
            FRIDAY_NOON,
            "Once on Fri 1 Jan 2027, 9:00 AM",
            [],
            id="once-passed",
        ),
        pytest.param(
            _time(schedule="every", hours=6, start="2027-01-29T01:00"),
            FRIDAY_NOON,
            "Every 6 hours",
            ["2027-01-29 13:00", "2027-01-29 19:00", "2027-01-30 01:00"],
            id="every-n-hours",
        ),
        pytest.param(
            _time(schedule="daily", time="08:00"),
            FRIDAY_NOON,
            "Every day at 8:00 AM",
            ["2027-01-30 08:00", "2027-01-31 08:00", "2027-02-01 08:00"],
            id="daily",
        ),
        pytest.param(
            _time(schedule="weekly", days=["mon", "tue", "wed", "thu", "fri"], time="08:00"),
            FRIDAY_NOON,
            "Weekdays at 8:00 AM",
            ["2027-02-01 08:00", "2027-02-02 08:00", "2027-02-03 08:00"],
            id="weekdays",
        ),
        pytest.param(
            _time(schedule="monthly", day=31, time="21:30"),
            FRIDAY_NOON,
            "Monthly on the 31st at 9:30 PM (the last day in shorter months)",
            ["2027-01-31 21:30", "2027-02-28 21:30", "2027-03-31 21:30"],
            id="monthly-31st",
        ),
        pytest.param(
            # Day and weekday both set: either matches (Fridays, and the 15th).
            _time(schedule="cron", cron="30 9 15 * fri"),
            FRIDAY_NOON,
            "On the cron schedule 30 9 15 * fri",
            ["2027-02-05 09:30", "2027-02-12 09:30", "2027-02-15 09:30"],
            id="cron",
        ),
        pytest.param(
            # Regression: a stepped "*" day still filters (odd days only).
            _time(schedule="cron", cron="0 0 */2 * *"),
            FRIDAY_NOON,
            "On the cron schedule 0 0 */2 * *",
            ["2027-01-31 00:00", "2027-02-01 00:00", "2027-02-03 00:00"],
            id="cron-stepped-day",
        ),
        pytest.param(
            # 2:30 AM doesn't exist on 14 March 2027; that run lands after the gap.
            _time(schedule="daily", time="02:30"),
            datetime(2027, 3, 13, 12, tzinfo=NEW_YORK),
            "Every day at 2:30 AM",
            ["2027-03-14 03:30", "2027-03-15 02:30", "2027-03-16 02:30"],
            id="daily-across-spring-forward",
        ),
        pytest.param(
            # 1:00 AM happens twice on 7 November 2027; an hourly repeat keeps real hours.
            _time(schedule="every", hours=1, start="2027-11-07T00:00"),
            datetime(2027, 11, 7, 0, 30, tzinfo=NEW_YORK),
            "Every hour",
            ["2027-11-07 01:00", "2027-11-07 01:00", "2027-11-07 02:00"],
            id="hourly-across-fall-back",
        ),
    ],
)
def test_next_runs_and_describe(spec: dict, after: datetime, words: str, runs: list[str]) -> None:
    found = next_runs(spec, after, 3, NEW_YORK)

    assert describe(spec) == words
    assert [run.strftime("%Y-%m-%d %H:%M") for run in found] == runs
    # Every run is a real, distinct instant, in order.
    instants = [run.timestamp() for run in found]
    assert instants == sorted(set(instants))

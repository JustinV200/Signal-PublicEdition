"""Due once after each after_hour, local time."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from signal_backup.run.due import is_due

ZONE = ZoneInfo("America/New_York")


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=ZONE)


@pytest.mark.parametrize(
    "now, done_at, due",
    [
        ("2026-12-20T09:00", None, True),  # never run
        ("2026-12-20T02:59", "2026-12-19T03:30", False),  # before the hour: yesterday's counts
        ("2026-12-20T03:00", "2026-12-19T03:30", True),
        ("2026-12-20T09:00", "2026-12-20T03:00", False),
        ("2026-12-20T09:00", "2026-12-25T03:00", True),  # a time in the future proves nothing
        # Clocks jump from 02:00 to 03:00 on 2027-03-14, and back on 2027-11-07.
        ("2027-03-14T03:30", "2027-03-14T03:05", False),
        ("2027-11-07T03:30", "2027-11-07T01:30", True),
    ],
)
def test_due(now, done_at, due):
    stamp = _at(done_at).isoformat() if done_at else None
    status = {"last_good_at": None, "last_partial_at": stamp}

    assert is_due(status, _at(now), 3, ZONE) is due

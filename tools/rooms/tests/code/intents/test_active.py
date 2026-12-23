"""active_intents: ended by the author, ignored foreign ends, 2 h idle, activity extends."""

import logging

import pytest

from signal_rooms.code.intents import IntentRecord, active_intents

AUTHOR, OTHER = "aa" * 32, "cc" * 32
START_HASH = "bb" * 32
FIELDS = {"intent": "start", "repo": "a" * 16, "branch": "main", "paths": ["x"], "task": "t"}
HOUR = 3600


def _end(author):
    return IntentRecord(author, "dd" * 32, 10, {"intent": "end", "start": START_HASH})


def test_future_start_is_inactive():
    future = IntentRecord(AUTHOR, START_HASH, 10**9, FIELDS)
    assert active_intents([future], 100, lambda *_: None) == []


@pytest.mark.parametrize(
    ("extra", "now", "activity", "active"),
    [
        ([], 100, None, True),
        ([_end(AUTHOR)], 100, None, False),
        ([_end(OTHER)], 100, None, True),
        ([], 2 * HOUR, None, False),
        ([], 2 * HOUR - 60, None, True),
        ([], 2 * HOUR + 1800, HOUR, True),
        ([], 3 * HOUR, 10**12, False),  # future-dated activity is ignored
        ([IntentRecord(AUTHOR, "ee" * 32, 0, {"intent": "start"})], 100, None, True),
    ],
)
def test_active_table(extra, now, activity, active, caplog):
    start = IntentRecord(AUTHOR, START_HASH, 0, FIELDS)
    with caplog.at_level(logging.WARNING):
        found = active_intents([start, *extra], now, lambda *_: activity)
    assert [i.hash for i in found] == ([START_HASH] if active else [])
    if extra and extra[0].hash == "ee" * 32:
        assert "ee" * 32 in caplog.text  # the refused record is named, not silent

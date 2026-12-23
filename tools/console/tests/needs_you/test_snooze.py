"""Snooze presets turn into real local times."""

from datetime import datetime, timedelta

import pytest

from signal_console.needs_you import snooze_until


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute).astimezone()


@pytest.mark.parametrize(
    ("preset", "now", "expected"),
    [
        ("hour", _at(15, 9), _at(15, 10)),
        ("morning", _at(15, 7, 30), _at(15, 8)),
        ("morning", _at(15, 8), _at(16, 8)),
        ("morning", _at(15, 22), _at(16, 8)),
        ("week", _at(15, 9), _at(15, 9) + timedelta(days=7)),
    ],
)
def test_snooze_presets(preset, now, expected) -> None:
    assert snooze_until(preset, now) == expected


def test_unknown_preset_raises() -> None:
    with pytest.raises(ValueError):
        snooze_until("year", _at(15, 9))

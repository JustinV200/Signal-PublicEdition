"""Tests for keyforge.replay.player: the replay schedule, WPM scaling and special keys."""

import math

import pandas as pd
import pytest

# Importing pynput fails on Linux without an X display, and player.py imports it.
Key = pytest.importorskip("pynput.keyboard", exc_type=ImportError).Key

from keyforge.replay.player import replay_keystrokes  # noqa: E402


class FakeKeyboard:
    """Records presses, releases and sleeps in one timeline; can refuse some keys."""

    def __init__(self, events: list, refuse: set | None = None):
        self.events = events
        self.refuse = refuse or set()

    def press(self, key) -> None:
        if key in self.refuse:
            raise ValueError("can't press")
        self.events.append(("press", key))

    def release(self, key) -> None:
        self.events.append(("release", key))

    def type(self, string: str) -> None:
        self.events.append(("type", string))


def _table() -> pd.DataFrame:
    # Times in ms. First FlightTime is NaN (no previous key); a 0.2 ms dwell hits the 1 ms floor.
    return pd.DataFrame(
        {
            "char": ["a", " ", "\n", "é"],
            "FlightTime": [math.nan, 100.0, 0.0, 50.0],
            "DwellTime": [80.0, 0.2, 40.0, 60.0],
        }
    )


@pytest.mark.parametrize(("wpm", "scale"), [(40, 1.0), (80, 0.5), (20, 2.0), (0, 40.0)])
def test_replay_schedule_scales_with_wpm(wpm: int, scale: float) -> None:
    events: list = []
    keyboard = FakeKeyboard(events, refuse={"é"})
    replay_keystrokes(_table(), wpm, keyboard, sleep=lambda s: events.append(("sleep", s)))

    expected = [
        ("press", "a"), ("sleep", 0.080 * scale), ("release", "a"),
        ("sleep", 0.100 * scale), ("press", Key.space),
        ("sleep", max(0.2 * scale, 1) / 1000), ("release", Key.space),
        # FlightTime 0 means no wait before the key.
        ("press", Key.enter), ("sleep", 0.040 * scale), ("release", Key.enter),
        # A key pynput refuses is typed as the raw character instead.
        ("sleep", 0.050 * scale), ("type", "é"),
    ]  # fmt: skip
    # approx compares the sleep floats; for keys it falls back to plain equality.
    assert events == [(kind, pytest.approx(value)) for kind, value in expected]

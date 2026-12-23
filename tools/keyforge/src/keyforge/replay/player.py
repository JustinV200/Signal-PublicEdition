"""Types a keystroke table into the focused window with its predicted timings.

The timing is KeyForge's TypeIt replay, unchanged: wait each row's FlightTime, press,
hold for its DwellTime (at least 1 ms), release. Every delay is scaled by
BASELINE_WPM / wpm, so 80 WPM halves the delays and 20 WPM doubles them.
"""

import time
from collections.abc import Callable
from typing import Protocol

import pandas as pd

from keyforge.config import BASELINE_WPM
from keyforge.replay.keys import key_for

# The shortest key hold, in ms, however fast the WPM.
_MIN_DWELL_MS = 1
_MS_PER_SECOND = 1000.0


class KeyboardController(Protocol):
    """The part of pynput.keyboard.Controller replay uses."""

    def press(self, key) -> None: ...
    def release(self, key) -> None: ...
    def type(self, string: str) -> None: ...


def replay_keystrokes(
    keystrokes: pd.DataFrame,
    wpm: float,
    keyboard: KeyboardController,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Press and release each row's key in order, sleeping its scaled timings.

    Args:
        keystrokes: The predict_keystrokes table (char, FlightTime, DwellTime in ms).
        wpm: Target words per minute; values under 1 count as 1.
        keyboard: A pynput Controller (or a fake in tests).
        sleep: Sleeps for the given seconds; injectable for tests.
    """
    scale = BASELINE_WPM / max(1, wpm)
    for _, row in keystrokes.iterrows():
        flight_ms = row["FlightTime"]
        if pd.notna(flight_ms) and flight_ms > 0:
            sleep((flight_ms * scale) / _MS_PER_SECOND)
        char = row["char"]
        key = key_for(char)
        try:
            keyboard.press(key)
            sleep(max(row["DwellTime"] * scale, _MIN_DWELL_MS) / _MS_PER_SECOND)
            keyboard.release(key)
        except Exception:
            # pynput can't press some characters (non-ASCII on some layouts); typing the
            # raw character still gets it out, as the original did.
            keyboard.type(char)

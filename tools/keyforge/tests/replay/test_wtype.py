"""Tests for wtype replay: what it sends, when, and when it stops."""

import math
import subprocess

import pandas as pd
import pytest

from keyforge.replay import TypingUnavailable, wtype
from keyforge.replay.hyprland import Window

_TARGET = Window("0x1", False, "target")
# Each fake wtype call takes this long beyond its hold, like the real start-up.
_STARTUP_S = 0.013


class Rig:
    """A fake clock, sleep, wtype and focus, recording every send as (time, key, hold ms)."""

    def __init__(self, focus_moves_after: int = 99, returncode: int = 0):
        self.now = 0.0
        self.sent: list[tuple[float, str, int]] = []
        self.focus_moves_after = focus_moves_after
        self.returncode = returncode

    def replay(self, table: pd.DataFrame, wpm: float) -> None:
        wtype.replay_wtype(
            table,
            wpm,
            _TARGET,
            sleep=self.sleep,
            clock=lambda: self.now,
            run=self.run,
            active=self.active,
        )

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def run(self, argv: list[str], **options) -> subprocess.CompletedProcess:
        _, _, name, _, hold, _, released = argv
        assert released == name and options == {"start_new_session": True}
        self.sent.append((self.now, name, int(hold)))
        self.now += int(hold) / 1000 + _STARTUP_S
        return subprocess.CompletedProcess(argv, self.returncode)

    def active(self) -> Window:
        moved = len(self.sent) >= self.focus_moves_after
        return Window("0x2", False, "other") if moved else _TARGET


def _table(chars: str, dwell: list[float]) -> pd.DataFrame:
    flight = [math.nan] + [100.0] * (len(chars) - 1)
    return pd.DataFrame({"char": list(chars), "FlightTime": flight, "DwellTime": dwell})


def test_names_scaled_due_times_and_hold_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wtype, "repeat_delay_ms", lambda: 600)
    rig = Rig()
    rig.replay(_table("a é\n\t", [40.0, 0.2, 400.0, 40.0, 40.0]), wpm=20)

    assert [name for _, name, _ in rig.sent] == ["U0061", "space", "U00E9", "Return", "Tab"]
    # 20 WPM doubles every delay; holds are at least 1 ms and stay under the repeat delay.
    assert [hold for _, _, hold in rig.sent] == [80, 1, 550, 80, 80]
    # Each key is due one dwell plus one flight after the one before, start-up time included,
    # except where wtype itself ran longer (the 0.4 ms dwell has a 1 ms floor).
    times = [at for at, _, _ in rig.sent]
    assert times == pytest.approx([0.0, 0.280, 0.481, 1.481, 1.761])


@pytest.mark.parametrize(
    ("rig", "sent", "words"),
    [(Rig(focus_moves_after=2), 2, "focus moved"), (Rig(returncode=1), 1, "wtype failed")],
)
def test_stops_in_words(monkeypatch: pytest.MonkeyPatch, rig: Rig, sent: int, words: str) -> None:
    monkeypatch.setattr(wtype, "repeat_delay_ms", lambda: 600)
    with pytest.raises(TypingUnavailable, match=words):
        rig.replay(_table("abcd", [40.0] * 4), wpm=40)
    assert len(rig.sent) == sent

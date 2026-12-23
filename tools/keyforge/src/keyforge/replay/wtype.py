"""Types a keystroke table into a native Wayland window, one `wtype` call per key.

The timing is player.py's. The scale and minimum are repeated here because importing
player.py loads pynput, which fails without an X display.
"""

import subprocess
import time
from collections.abc import Callable

import pandas as pd

from keyforge.config import BASELINE_WPM
from keyforge.replay.hyprland import TypingUnavailable, Window, repeat_delay_ms, require_focus

_MIN_DWELL_MS = 1
_MS_PER_SECOND = 1000.0
# A hold this close to Hyprland's repeat delay could type the letter twice.
_REPEAT_MARGIN_MS = 50
# Characters whose xkb keysym name isn't their code point.
_KEYSYM_NAMES = {" ": "space", "\n": "Return", "\t": "Tab"}


def _run_to_the_end(argv: list[str], **options) -> subprocess.CompletedProcess:
    """Run argv and wait, never killing it.

    A wtype killed mid-press leaves the key down and repeating, and subprocess.run kills
    its child on Ctrl+C, so this waits on a bare Popen instead.
    """
    process = subprocess.Popen(argv, **options)
    return subprocess.CompletedProcess(argv, process.wait())


def replay_wtype(
    keystrokes: pd.DataFrame,
    wpm: float,
    window: Window,
    *,
    active: Callable[[], Window],
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    run: Callable[..., subprocess.CompletedProcess] = _run_to_the_end,
) -> None:
    """Type each row's key into window with its scaled timings.

    Args:
        keystrokes: The predict_keystrokes table (char, FlightTime, DwellTime in ms).
        wpm: Target words per minute; values under 1 count as 1.
        window: The window to type into; typing stops if focus leaves it.
        active: The window keys would reach now; raises when it isn't safe to type.
        sleep: Sleeps for the given seconds; injectable for tests, as are the next two.
        clock: A monotonic clock in seconds.
        run: Runs the wtype command and returns its exit code.

    Raises:
        TypingUnavailable: Focus moved, `active` refused, or wtype is missing or failed.
    """
    scale = BASELINE_WPM / max(1, wpm)
    max_hold_ms = repeat_delay_ms() - _REPEAT_MARGIN_MS
    # When the next step is due. Counting from here keeps wtype's start-up time (about
    # 13 ms a key) from adding to the predicted delays.
    due = clock()
    for _, row in keystrokes.iterrows():
        flight_ms = row["FlightTime"]
        if pd.notna(flight_ms) and flight_ms > 0:
            due += flight_ms * scale / _MS_PER_SECOND
        sleep(max(0.0, due - clock()))
        require_focus(window, active())
        dwell_ms = max(row["DwellTime"] * scale, _MIN_DWELL_MS)
        start = clock()
        _send(row["char"], max(1, min(round(dwell_ms), max_hold_ms)), run)
        due = start + dwell_ms / _MS_PER_SECOND


def _send(char: str, hold_ms: int, run: Callable[..., subprocess.CompletedProcess]) -> None:
    """Press, hold and release one character's key."""
    name = _KEYSYM_NAMES.get(char, f"U{ord(char):04X}")
    argv = ["wtype", "-P", name, "-s", str(hold_ms), "-p", name]
    try:
        # Its own session, so Ctrl+C in the terminal doesn't reach it mid-press.
        done = run(argv, start_new_session=True)
    except OSError as error:
        raise TypingUnavailable(f"can't run wtype ({error}): sudo pacman -S wtype") from error
    if done.returncode != 0:
        raise TypingUnavailable(f"wtype failed (exit {done.returncode}) on {char!r}")

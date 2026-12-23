"""Picks how to type into the focused window: pynput, or wtype for native Wayland windows.

The one place replay chooses by platform. pynput is imported only when it's used,
because importing it fails on Linux without an X display.
"""

import os
import sys
from collections.abc import Callable, Collection
from functools import partial

import pandas as pd

from keyforge.replay.hyprland import TypingUnavailable, active_window, require_focus
from keyforge.replay.wtype import replay_wtype


class _Checked:
    """A pynput Controller that runs `check` before each press, and so can refuse it."""

    def __init__(self, keyboard, check: Callable[[], None]):
        self._keyboard = keyboard
        self._check = check

    def press(self, key) -> None:
        self._check()
        self._keyboard.press(key)

    def release(self, key) -> None:
        # Never refused: a key that went down has to come up.
        self._keyboard.release(key)

    def type(self, string: str) -> None:
        self._check()
        self._keyboard.type(string)


def type_keystrokes(keystrokes: pd.DataFrame, wpm: float, passive_layers: Collection[str]) -> None:
    """Type the keystroke table into the focused window with its predicted timings.

    Args:
        keystrokes: The predict_keystrokes table (char, FlightTime, DwellTime in ms).
        wpm: Target words per minute.
        passive_layers: Wayland layer namespaces that may stay open while typing.

    Raises:
        TypingUnavailable: KeyForge can't type into this window, or had to stop.
    """
    if sys.platform != "linux" or not os.environ.get("WAYLAND_DISPLAY"):
        _replay_pynput(keystrokes, wpm)
        return
    active = partial(active_window, passive_layers)
    window = active()
    if not window.xwayland:
        replay_wtype(keystrokes, wpm, window, active=active)
        return
    # pynput silently drops these in XWayland windows, and wtype types wrong characters.
    non_ascii = sorted({char for char in keystrokes["char"] if not char.isascii()})
    if non_ascii:
        raise TypingUnavailable(
            f"this window takes ASCII only, and the text has {' '.join(non_ascii)}"
        )
    _replay_pynput(keystrokes, wpm, lambda: require_focus(window, active()))


def _replay_pynput(
    keystrokes: pd.DataFrame, wpm: float, check: Callable[[], None] | None = None
) -> None:
    """Replay with pynput; `check`, when given, runs before every press."""
    try:
        from pynput.keyboard import Controller

        from keyforge.replay.player import replay_keystrokes

        keyboard = Controller()
    except Exception as error:
        # pynput raises ImportError or an Xlib error, over several lines.
        raise TypingUnavailable("can't type here: pynput found no display") from error
    replay_keystrokes(keystrokes, wpm, _Checked(keyboard, check) if check else keyboard)

"""Tests for type_keystrokes: which way it types, and what it refuses."""

import sys
from types import SimpleNamespace

import pandas as pd
import pytest

from keyforge.replay import TypingUnavailable, type_keystrokes, typing
from keyforge.replay.hyprland import Window


@pytest.mark.parametrize(
    ("platform", "wayland", "xwayland", "text", "used"),
    [
        ("win32", None, None, "é", ["pynput a"]),
        ("linux", None, None, "é", ["pynput a"]),
        ("linux", "wayland-1", False, "é", ["wtype"]),
        # XWayland: pynput, stopping at the key after focus leaves.
        ("linux", "wayland-1", True, "a", ["pynput a", "focus moved"]),
        ("linux", "wayland-1", True, "é", ["ASCII only"]),
    ],
)
def test_picks_how_to_type(
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    wayland: str | None,
    xwayland: bool | None,
    text: str,
    used: list[str],
) -> None:
    log: list[str] = []
    focused = [Window("0x1", bool(xwayland), "target")]

    class Controller:
        def press(self, key: str) -> None:
            log.append(f"pynput {key}")

    def replay_keystrokes(_table, _wpm, keyboard) -> None:
        keyboard.press("a")
        if xwayland:
            focused[0] = Window("0x2", True, "other")
            keyboard.press("b")

    # Fakes for pynput and player.py, which can't be imported without a display.
    keyboard_module = SimpleNamespace(Controller=Controller)
    monkeypatch.setitem(sys.modules, "pynput", SimpleNamespace(keyboard=keyboard_module))
    monkeypatch.setitem(sys.modules, "pynput.keyboard", keyboard_module)
    player = SimpleNamespace(replay_keystrokes=replay_keystrokes)
    monkeypatch.setitem(sys.modules, "keyforge.replay.player", player)
    monkeypatch.setattr(typing, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(typing, "active_window", lambda _passive: focused[0])
    monkeypatch.setattr(typing, "replay_wtype", lambda *_args, **_kw: log.append("wtype"))
    if wayland:
        monkeypatch.setenv("WAYLAND_DISPLAY", wayland)
    else:
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)

    try:
        type_keystrokes(pd.DataFrame({"char": [text]}), 40, ())
    except TypingUnavailable as error:
        log.append(str(error))

    assert len(log) == len(used)
    assert all(expected in got for expected, got in zip(used, log, strict=True))

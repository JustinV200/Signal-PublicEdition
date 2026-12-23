"""Tests for the Lua input guard itself, run with a stub `hl` (skipped without `lua`)."""

import shutil
import subprocess
from pathlib import Path

import pytest

from sleepmode.hyprland.input_watch import GUARD_FILE, WAKE_WORDS
from sleepmode.hyprland.screens import _WAKE_LUA

LUA = shutil.which("lua")
pytestmark = pytest.mark.skipif(LUA is None, reason="needs lua")

# The stub records what the guard did: `woke` once it turns the screens on.
STUB = """
local woke, pointer = false, { x = 0, y = 0 }
local on_key, binds, timers, told = nil, {}, {}, {}
hl = {
  dsp = { dpms = function() return "dpms" end, event = function(t) return t end },
  dispatch = function(x) if x == "dpms" then woke = true else told[#told + 1] = x end end,
  on = function(_, f) on_key = f; return { remove = function() end } end,
  bind = function(key, f) binds[key] = f; return { remove = function() end } end,
  get_cursor_pos = function() return { x = pointer.x, y = pointer.y } end,
  timer = function(f, o)
    timers[o.type] = f
    return { set_enabled = function() end }
  end,
}
local function arm() timers.oneshot() end
local function move(x, y) pointer.x, pointer.y = x, y; timers["repeat"]() end
"""
CFG = (
    "{ mouse = true, px = 100, window_ms = 1500, poll_ms = 100, grace_ms = 5000, "
    "ignored = { [172] = true } }"
)


@pytest.mark.parametrize(
    ("actions", "woke"),
    [
        ("arm() on_key(38, 0, 1)", True),
        ("arm() on_key(172, 0, 1)", False),
        ("arm() on_key(38, 0, 0)", False),
        ('on_key(38, 0, 1) binds["mouse:272"]()', False),  # still in the grace period
        ("arm() move(1, 0) move(3, 2) move(1, 1) move(4, 0)", False),
        ("arm() move(10, 0) move(900, 500)", False),  # a warp: only two positions
        ("arm() move(0, 0) move(60, 0) move(0, 0) move(130, 0)", True),
        ('arm() binds["mouse:272"]()', True),
        ('arm() binds["mouse_down"]()', True),
        ('arm() binds["mouse:276"]()', True),
    ],
    ids=["key", "media key", "release", "grace", "jitter", "warp", "shake", "click"]
    + ["wheel", "side button"],
)
def test_what_wakes(tmp_path: Path, actions: str, woke: bool) -> None:
    assert _run_guard(tmp_path, f"{actions}\nprint(woke)") == str(woke).lower()


def test_only_a_key_wakes_when_the_mouse_is_left_out(tmp_path: Path) -> None:
    cfg = CFG.replace("mouse = true", "mouse = false")
    actions = 'arm() print(binds["mouse:272"], timers["repeat"], woke) on_key(38, 0, 1) print(woke)'
    assert _run_guard(tmp_path, actions, cfg).split() == ["nil", "nil", "false", "true"]


def test_a_wake_tells_the_keeper_as_it_removes_the_guard(tmp_path: Path) -> None:
    # Twice: with no guard left there's nobody to tell.
    printed = _run_guard(tmp_path, f"{_WAKE_LUA}\n{_WAKE_LUA}\nprint(#told, told[1], SIGNAL_SLEEP)")
    assert printed.split("\t") == ["1", f"signal-sleep {WAKE_WORDS}", "nil"]


def _run_guard(tmp_path: Path, actions: str, cfg: str = CFG) -> str:
    guard = GUARD_FILE.read_text(encoding="utf-8").replace("@CFG@", cfg, 1)
    script = tmp_path / "guard_test.lua"
    script.write_text(f"{STUB}\n{guard}\n{actions}\n", encoding="utf-8")
    done = subprocess.run([LUA, str(script)], capture_output=True, text=True, check=True)
    return done.stdout.strip()

"""The guard around every test (support/guard.py) blocks each way out to the real PC.

Every row checks the stub is in place before calling it, and calls with something
harmless, so a broken guard fails here without doing anything.
"""

import logging
import subprocess
import sys

import pytest
from support.guard import RealPcTouched

from sleepmode import cli, wiring
from sleepmode.config import LOG_FILE, STATE_FILE
from sleepmode.lighting import openrgb_server
from sleepmode.screens import ddc

HARMLESS_COMMANDS = {
    "timer (schtasks)": ["schtasks", "/?"],
    "timer (systemctl)": ["systemctl", "--version"],
    "timer (systemd-run)": ["systemd-run", "--version"],
    "screens (hyprctl)": ["hyprctl", "version"],
    "lights (openrgb)": ["openrgb", "--help"],
    "keeper": [sys.executable, "-m", "sleepmode", "keeper", "--help"],
    "cover window": [sys.executable, "-m", "sleepmode.hyprland.cover_window", "--help"],
    "whiteboard daemon": ["uv", "--version"],
}


@pytest.mark.parametrize("argv", HARMLESS_COMMANDS.values(), ids=HARMLESS_COMMANDS)
def test_no_program_runs_but_python_code_and_lua(no_real_pc, argv) -> None:
    assert subprocess.Popen.__name__ == "GuardedPopen"
    with pytest.raises(RealPcTouched):
        subprocess.run(argv, capture_output=True, check=False)
    assert len(no_real_pc) == 1
    no_real_pc.clear()


@pytest.mark.parametrize(
    ("module", "name", "call"),
    [
        (openrgb_server, "_try_connect", lambda: openrgb_server._try_connect()),
        (wiring, "SleepDeps", lambda: wiring.build_sleep_mode()),
        (wiring, "NightViewClient", lambda: wiring.night_view_for_keeper()),
    ],
    ids=["OpenRGB's server", "the real SleepMode", "the real whiteboard"],
)
def test_the_real_collaborators_cant_be_built(no_real_pc, module, name, call) -> None:
    assert getattr(module, name).__name__ == "blocked"
    with pytest.raises(RealPcTouched):
        call()
    assert no_real_pc
    no_real_pc.clear()


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 calls")
@pytest.mark.parametrize("what", ["windows", "input hooks", "DDC", "keep-awake"])
def test_no_win32_call_reaches_the_desktop(no_real_pc, what) -> None:
    from sleepmode.keeper import awake, blackout, input_hooks

    module, name, call = {
        "windows": (blackout, "_user32", lambda: blackout.BlackoutWindows([(0, 0, 1, 1)])),
        "input hooks": (input_hooks, "_user32", lambda: input_hooks._user32()),
        "DDC": (ddc, "_dxva2", lambda: ddc.read_power_mode(0)),
        "keep-awake": (awake, "_set_state", lambda: awake.hold_awake(False)),
    }[what]
    assert getattr(module, name).__name__ == "blocked"
    with pytest.raises(RealPcTouched):
        call()
    assert no_real_pc
    no_real_pc.clear()


def test_the_real_state_and_log_files_are_out_of_reach(tmp_path) -> None:
    assert wiring.STATE_FILE == tmp_path / "state.json" != STATE_FILE
    handlers = list(logging.getLogger().handlers)
    cli._configure_logging()
    assert logging.getLogger().handlers == handlers
    assert not any(
        getattr(h, "baseFilename", None) == str(LOG_FILE) for h in logging.getLogger().handlers
    )

"""daemon/console.py: a console-less daemon gets a hidden console that shrugs off Ctrl+C."""

import os
import subprocess
import sys

import pytest

# Runs in a process with no console, like the pythonw daemon. A CTRL_C_EVENT to the whole
# console must not stop it, and the console must have no window (a window is what got
# closed, killing agent CLIs with 0xC000013A).
CHILD_CODE = """
import ctypes, time
from analysis_chamber.daemon.console import attach_hidden_console
kernel32 = ctypes.WinDLL("kernel32")
kernel32.GetConsoleWindow.restype = ctypes.c_void_p
# Clear the ignore-Ctrl+C flag inherited from pytest, so only the fix can set it.
kernel32.SetConsoleCtrlHandler(None, False)
made = attach_hidden_console()
kernel32.GenerateConsoleCtrlEvent(0, 0)
time.sleep(0.5)
print(made, kernel32.GetConsoleCP() != 0, kernel32.GetConsoleWindow() is None)
"""
CHILD_TIMEOUT_S = 30


@pytest.mark.skipif(sys.platform != "win32", reason="Windows consoles")
def test_consoleless_process_gets_a_windowless_console_that_ignores_ctrl_c() -> None:
    # The base interpreter, not the venv launcher: the launcher is a console program and,
    # started without a console, would hand its child a new (windowed) one.
    done = subprocess.run(
        [sys._base_executable, "-c", CHILD_CODE],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
        creationflags=subprocess.DETACHED_PROCESS,
        capture_output=True,
        text=True,
        timeout=CHILD_TIMEOUT_S,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["True", "True", "True"]

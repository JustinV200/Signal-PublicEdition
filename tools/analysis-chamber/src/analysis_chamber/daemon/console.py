"""Give the windowless daemon a hidden console, so its console children never open a window.

Part of analysis_chamber.daemon; `serve` calls it once at startup. The logon task runs the
daemon under pythonw, which has no console, so Windows gives every console child it starts
(claude.exe, uv.exe) a new console. Windows 11 hands each new console to Windows Terminal (the
default terminal app), which opens a visible window per child. Closing that window, or a
Ctrl+C typed into it, ends the child with 0xC000013A (STATUS_CONTROL_C_EXIT) and fails the
run. With a hidden console of the daemon's own, children inherit it: no window to close.
"""

import ctypes
import logging
import sys
from ctypes import wintypes

logger = logging.getLogger(__name__)

ALLOC_CONSOLE_MODE_NO_WINDOW = 2  # consoleapi.h ALLOC_CONSOLE_MODE
ALLOC_CONSOLE_RESULT_NEW_CONSOLE = 1  # consoleapi.h ALLOC_CONSOLE_RESULT


class _AllocConsoleOptions(ctypes.Structure):
    """ALLOC_CONSOLE_OPTIONS (consoleapi.h)."""

    _fields_ = [
        ("mode", ctypes.c_int),
        ("useShowWindow", wintypes.BOOL),
        ("showWindow", wintypes.WORD),
    ]


def attach_hidden_console() -> bool:
    """Give this process a console with no window, unless it already has a console.

    A new console also ignores Ctrl+C (inherited by children), because the daemon now
    shares it with every agent CLI and the code they run: a stray CTRL_C_EVENT sent to
    "all processes on this console" must not stop the daemon. A console the daemon was
    started in (`analysis-chamber serve` in a terminal) is left alone, so Ctrl+C still
    stops it there.

    Returns:
        Always False on POSIX. Otherwise True if a new hidden console was made; False if
        one already existed or Windows can't make one (logged; children then get their
        own consoles, as before).
    """
    if sys.platform != "win32":
        return False  # no console windows on POSIX
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    # Windows 11 24H2+ only; older Windows has no windowless AllocConsole.
    alloc = getattr(kernel32, "AllocConsoleWithOptions", None)
    if alloc is None:
        logger.warning("no AllocConsoleWithOptions; agent CLIs may open terminal windows")
        return False
    alloc.restype = ctypes.c_long  # HRESULT
    options = _AllocConsoleOptions(ALLOC_CONSOLE_MODE_NO_WINDOW, False, 0)
    result = ctypes.c_int(0)
    status = alloc(ctypes.byref(options), ctypes.byref(result))
    if status < 0:
        logger.warning("hidden console refused (HRESULT %#x)", status & 0xFFFFFFFF)
        return False
    if result.value != ALLOC_CONSOLE_RESULT_NEW_CONSOLE:
        return False
    if not kernel32.SetConsoleCtrlHandler(None, True):
        logger.warning("cannot ignore Ctrl+C: %s", ctypes.WinError(ctypes.get_last_error()))
    logger.info("daemon has a hidden console; its console children open no windows")
    return True

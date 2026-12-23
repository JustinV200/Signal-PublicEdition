"""idle_ms: how long since the last keyboard or mouse input anywhere on this PC.

Windows: GetLastInputInfo gives the tick count of the last input, GetTickCount the
tick count now; both are 32-bit and wrap every 49.7 days, so the difference is taken
mod 2^32. Linux: logind's session idle hint (`IdleSinceHint`, microseconds since the
epoch, then `IdleHint`). Input is system-wide and synthetic input counts too, which is
why callers only trust a short window right before a prompt (see tools/brief's prompt
hook).
"""

import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

TICK_WRAP = 2**32
LOGINCTL_TIMEOUT_S = 2


class _LastInputInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def idle_ms() -> int:
    """Milliseconds since the last input event.

    Raises:
        OSError: The platform has no idle source (no logind session, no hint) or
            GetLastInputInfo failed.
    """
    return _windows_idle_ms() if sys.platform == "win32" else _logind_idle_ms()


def _windows_idle_ms() -> int:
    user32 = ctypes.WinDLL("user32")
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetTickCount.restype = wintypes.DWORD
    info = _LastInputInfo(cbSize=ctypes.sizeof(_LastInputInfo))
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        raise OSError("GetLastInputInfo failed")
    return (kernel32.GetTickCount() - info.dwTime) % TICK_WRAP


def _logind_idle_ms() -> int:
    session = os.environ.get("XDG_SESSION_ID")
    if not session:
        raise OSError("XDG_SESSION_ID is not set")
    command = ["loginctl", "show-session", session, "-p", "IdleSinceHint", "-p", "IdleHint"]
    # A missing loginctl is already FileNotFoundError (an OSError); a timeout is not.
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=LOGINCTL_TIMEOUT_S)
    except subprocess.TimeoutExpired as error:
        raise OSError("loginctl timed out") from error
    if done.returncode != 0:
        raise OSError(f"loginctl failed ({done.returncode})")
    return parse_logind_idle(done.stdout, time.time())


def parse_logind_idle(output: str, now_s: float) -> int:
    """Idle milliseconds from `loginctl show-session` output.

    IdleHint=no means active right now (0 ms), even though logind also stamps
    IdleSinceHint when a session turns active. IdleHint=yes with IdleSinceHint
    (microseconds since the epoch) gives now minus that; anything else is unknown.

    Raises:
        OSError: The output has no usable hint.
    """
    fields = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
    since_us = fields.get("IdleSinceHint", "0").strip()
    hint = fields.get("IdleHint", "").strip()
    if hint == "no":
        return 0
    if hint == "yes" and since_us.isdigit() and int(since_us) > 0:
        return max(0, int(now_s * 1000) - int(since_us) // 1000)
    raise OSError("logind has no idle hint")

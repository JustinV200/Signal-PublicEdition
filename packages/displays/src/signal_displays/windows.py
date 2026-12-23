"""Windows monitor listing (ctypes EnumDisplayMonitors + GetMonitorInfoW), used by monitors.py.

Bounds are physical desktop pixels: enumeration runs with a per-monitor-DPI-aware
thread context, so a scaled primary display doesn't distort the projector's position.
Each monitor also carries its Windows display scale (GetDpiForMonitor).
"""

from __future__ import annotations

import contextlib
import ctypes
import logging
from collections.abc import Iterator
from ctypes import wintypes

from signal_displays.friendly_names import friendly_names
from signal_displays.monitors import Monitor

log = logging.getLogger(__name__)

MONITORINFOF_PRIMARY = 0x1
MDT_EFFECTIVE_DPI = 0
BASE_DPI = 96
# DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, a pseudo-handle defined as ((HANDLE)-4).
_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)

# This module is only imported on Windows (WINFUNCTYPE doesn't exist elsewhere).
_MonitorEnumProc = ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM
)


class _MonitorInfoEx(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


def list_windows_monitors() -> list[Monitor]:
    """List every attached monitor with its physical-pixel desktop bounds.

    Friendly names are best-effort: if the display-config API fails, they're
    empty strings and a warning is logged.

    Raises:
        OSError: If EnumDisplayMonitors or GetMonitorInfoW fails.
    """
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    handles: list[int] = []

    def collect(handle: int, _hdc: int, _rect: object, _data: int) -> bool:
        handles.append(handle)
        return True

    callback = _MonitorEnumProc(collect)
    with _per_monitor_dpi(user32):
        if not user32.EnumDisplayMonitors(None, None, callback, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        infos = [_monitor_info(user32, handle) for handle in handles]
        scales = [_monitor_scale(handle) for handle in handles]
    try:
        names = friendly_names()
    except OSError as error:
        log.warning("monitor friendly names unavailable: %s", error)
        names = {}
    return [
        _to_monitor(info, names.get(info.szDevice, ""), scale, handle)
        for info, scale, handle in zip(infos, scales, handles, strict=True)
    ]


@contextlib.contextmanager
def _per_monitor_dpi(user32: ctypes.WinDLL) -> Iterator[None]:
    # Thread-scoped, so the rest of the process keeps its own DPI awareness.
    set_context = user32.SetThreadDpiAwarenessContext
    set_context.restype = ctypes.c_void_p
    set_context.argtypes = [ctypes.c_void_p]
    previous = set_context(_PER_MONITOR_AWARE_V2)
    try:
        yield
    finally:
        if previous:
            set_context(previous)


def _monitor_info(user32: ctypes.WinDLL, handle: int) -> _MonitorInfoEx:
    info = _MonitorInfoEx()
    info.cbSize = ctypes.sizeof(info)
    if not user32.GetMonitorInfoW(wintypes.HMONITOR(handle), ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    return info


def _monitor_scale(handle: int) -> float:
    dpi_x, dpi_y = wintypes.UINT(), wintypes.UINT()
    result = ctypes.WinDLL("shcore").GetDpiForMonitor(
        wintypes.HMONITOR(handle), MDT_EFFECTIVE_DPI, ctypes.byref(dpi_x), ctypes.byref(dpi_y)
    )
    if result != 0:
        raise OSError(f"GetDpiForMonitor failed with HRESULT {result:#x}")
    return dpi_x.value / BASE_DPI


def _to_monitor(info: _MonitorInfoEx, friendly_name: str, scale: float, handle: int) -> Monitor:
    rect = info.rcMonitor
    return Monitor(
        device_name=info.szDevice,
        friendly_name=friendly_name,
        x=rect.left,
        y=rect.top,
        width=rect.right - rect.left,
        height=rect.bottom - rect.top,
        is_primary=bool(info.dwFlags & MONITORINFOF_PRIMARY),
        scale=scale,
        handle=handle,
    )

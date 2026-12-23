"""This computer: OS, CPU, RAM, GPUs and the disk the room folders live on.

Part of membership/report/collect. Each value is read on its own, and one that can't be read is
None, never a guess.
"""

import os
import platform
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from signal_rooms.membership.report.collect.gpu import gpus

GIB = 1024**3
_FREE_STEP_GB = 10  # free space is rounded down to this, so noise isn't a change


def computer(disk_of: Path) -> dict[str, Any]:
    """The report's `computer` object; `disk_of` is any folder on the disk to measure."""
    disk = _safely(lambda: shutil.disk_usage(disk_of))
    return {
        "os": _safely(_os_name),
        "cpu": _safely(_cpu_name),
        "cores": os.cpu_count(),
        "ram_gb": _safely(_ram_gb),
        "gpus": _safely(gpus) or [],
        "disk_gb": disk.total // GIB if disk else None,
        "disk_free_gb": disk.free // GIB // _FREE_STEP_GB * _FREE_STEP_GB if disk else None,
    }


def _safely(read: Callable[[], Any]) -> Any:
    """`read()`, or None when the system won't say."""
    try:
        return read()
    except (OSError, ValueError):
        return None


def _os_name() -> str | None:
    return f"{platform.system()} {platform.release()}".strip() or None


def _cpu_name() -> str | None:
    if sys.platform == "win32":
        import winreg

        path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip() or None
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("model name"):
                return line.partition(":")[2].strip() or None
    return platform.processor().strip() or None


def _ram_gb() -> int | None:
    """Installed memory, rounded to the nearest GiB."""
    if sys.platform == "win32":
        return _windows_ram_gb()
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                return round(int(line.split()[1]) * 1024 / GIB)  # the file counts KiB
    return None


def _windows_ram_gb() -> int | None:
    import ctypes
    from ctypes import wintypes

    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("length", wintypes.DWORD),
            ("load", wintypes.DWORD),
            *[(f"value{i}", ctypes.c_ulonglong) for i in range(7)],  # value0: total physical
        ]

    status = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return round(status.value0 / GIB)

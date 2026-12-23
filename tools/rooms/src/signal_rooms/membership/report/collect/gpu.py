"""The GPUs and their video memory: nvidia-smi first, then the Windows display registry.

Part of membership/report/collect.
"""

import sys
from typing import Any

from signal_rooms.membership.report.collect.run import run_text

_SMI = ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"]
_SMI_TIMEOUT_S = 5.0
_DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
_MAX_ADAPTERS = 16  # subkeys 0000..0015


def gpus() -> list[dict[str, Any]]:
    """`[{"name", "vram_gb"}]`; `[]` when nothing can be read."""
    text = run_text(_SMI, _SMI_TIMEOUT_S)
    if text is None:
        return _registry_gpus()
    found = []
    for line in text.splitlines():
        name, comma, mib = line.rpartition(",")
        if comma:
            vram = mib.strip()
            gib = round(int(vram) / 1024) if vram.isdigit() else None
            found.append({"name": name.strip(), "vram_gb": gib})
    return found


def _registry_gpus() -> list[dict[str, Any]]:
    """The display adapters Windows knows (any vendor); `[]` elsewhere."""
    if sys.platform != "win32":
        return []
    import winreg

    found = []
    for index in range(_MAX_ADAPTERS):
        try:
            path = rf"{_DISPLAY_CLASS}\{index:04d}"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                name = str(winreg.QueryValueEx(key, "DriverDesc")[0]).strip()
                found.append({"name": name, "vram_gb": _vram_gb(key)})
        except OSError:
            continue  # no such adapter, or not readable
    return found


def _vram_gb(key: Any) -> int | None:
    """The adapter's memory in GiB; some drivers store it as raw bytes."""
    import winreg

    try:
        size = winreg.QueryValueEx(key, "HardwareInformation.qwMemorySize")[0]
    except OSError:
        return None
    if isinstance(size, bytes):
        size = int.from_bytes(size, "little")
    return round(size / 1024**3) if isinstance(size, int) else None

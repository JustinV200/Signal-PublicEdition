"""bitlocker_state: whether BitLocker protects a drive, checked without admin rights.

`manage-bde -status` needs an elevated prompt, so this reads the Shell's
System.Volume.BitLockerProtection property instead (any user can). Its values,
as Windows Explorer uses them: 1 on, 2 off, 3 encrypting, 4 decrypting, 5
suspended, 6 on but locked. Anything else is reported as unknown.
"""

import subprocess

from rcs_tool.config import NO_WINDOW

ON = "on"
OFF = "off"
UNKNOWN = "unknown"
_STATES = {"1": ON, "2": OFF, "3": "encrypting", "4": "decrypting", "5": "suspended", "6": ON}
_TIMEOUT_S = 20


def bitlocker_state(drive: str) -> str:
    """BitLocker's state on `drive` ("C:"), or "unknown" if it can't be read.

    Args:
        drive: A drive letter with its colon.

    Returns:
        "on", "off", "encrypting", "decrypting", "suspended" or "unknown".
    """
    if len(drive) != 2 or not drive[0].isalpha() or drive[1] != ":":
        return UNKNOWN
    script = (
        f"(New-Object -ComObject Shell.Application).NameSpace('{drive}')"
        ".Self.ExtendedProperty('System.Volume.BitLockerProtection')"
    )
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_S,
            check=False,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return UNKNOWN
    return _STATES.get(completed.stdout.strip(), UNKNOWN)

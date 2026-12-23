"""disk_encryption_state: the one place that picks BitLocker (Windows) or LUKS (elsewhere)."""

import os
from pathlib import Path


def disk_encryption_state(folder: Path) -> str:
    """Whether the disk holding `folder` is encrypted.

    Returns:
        "on", "off" or "unknown"; BitLocker can also say "encrypting", "decrypting"
        or "suspended".
    """
    if os.name == "nt":
        from rcs_tool.pairing.bitlocker import bitlocker_state

        return bitlocker_state(folder.resolve().drive)
    from rcs_tool.pairing.luks import luks_state

    return luks_state(folder.resolve())

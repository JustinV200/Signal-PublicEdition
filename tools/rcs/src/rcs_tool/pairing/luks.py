"""luks_state: whether LUKS encrypts the disk under a folder, checked without root.

`findmnt` names the device the folder is on and `lsblk -s` what that device sits on.
Anything unusual (several disks, btrfs over more than one device, tmpfs, a program
that's missing or fails) is "unknown", never "on".
"""

import json
import subprocess
from pathlib import Path

from rcs_tool.pairing.bitlocker import OFF, ON, UNKNOWN

_TIMEOUT_S = 20
_BTRFS_SYSFS = Path("/sys/fs/btrfs")


def luks_state(folder: Path) -> str:
    """LUKS protection of the disk holding `folder` (or its nearest existing parent).

    Returns:
        "on", "off" or "unknown".
    """
    try:
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent
        found = _query("findmnt", "-J", "-v", "-o", "SOURCE,FSTYPE,UUID", "-T", str(folder))
        mount = found["filesystems"][0]
        source = mount["source"]
        if not source.startswith("/dev/"):
            return UNKNOWN
        if mount["fstype"] == "btrfs" and _btrfs_devices(mount["uuid"]) != 1:
            return UNKNOWN
        devices = _query("lsblk", "-J", "-s", "-o", "NAME,TYPE,FSTYPE", source)["blockdevices"]
        if len(devices) != 1:
            return UNKNOWN
        return _protection(devices[0])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError):
        return UNKNOWN
    except (TypeError, AttributeError):  # JSON of an unexpected shape
        return UNKNOWN


def _query(*argv: str) -> dict:
    """Run a util-linux query and parse its JSON.

    Raises:
        OSError, subprocess.SubprocessError, ValueError: it couldn't run, failed,
            timed out or printed something else.
    """
    done = subprocess.run(
        list(argv), capture_output=True, text=True, timeout=_TIMEOUT_S, check=True
    )
    return json.loads(done.stdout)


def _btrfs_devices(uuid: str) -> int:
    """How many devices the btrfs filesystem spans (findmnt names only one of them).

    Raises:
        OSError: sysfs has no such filesystem.
    """
    return len(list((_BTRFS_SYSFS / uuid / "devices").iterdir()))


def _protection(node: dict) -> str:
    """The answer for one lsblk node; its `children` are the devices it sits on."""
    below = node.get("children", [])
    if node["type"] == "crypt":
        # dm-verity and plain dm-crypt also read as crypt: only a LUKS header counts.
        is_luks = below and all(child["fstype"] == "crypto_LUKS" for child in below)
        return ON if is_luks else UNKNOWN
    if not below:
        return OFF if node["type"] == "disk" else UNKNOWN
    answers = {_protection(child) for child in below}
    return answers.pop() if len(answers) == 1 else UNKNOWN

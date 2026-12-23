"""remote-devices.json on disk: the Device record, reading and writing the file, and its errors.

Split from devices.py (the pairing logic) so each stays small. A file that
exists but can't be read or parsed raises DevicesFileError, never reads as
"no phones" (which the app would take as "unpaired" and forget its token).
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from signal_jsonstate import StateFileError, read_bytes_retrying, write_json_atomic

from signal_console.state_files import ensure_state_dir

DEVICES_KEY = "devices"


class PhoneError(ValueError):
    """A pairing request that can't be met (bad label, too many phones); the words say why."""


class DevicesFileError(PhoneError):
    """remote-devices.json exists but can't be read, parsed or written; it never unpairs a phone."""


@dataclass(frozen=True)
class Device:
    """One paired phone.

    Attributes:
        label: The owner's name for it ("Pixel"); unique, case-insensitively.
        digest: SHA-256 hex of its device token (never the token).
        paired_at: Epoch seconds it was paired.
        last_used_at: Epoch seconds of its first login key on the last day it asked
            for one (or when it was paired); only that first use is written.
    """

    label: str
    digest: str
    paired_at: float
    last_used_at: float


def load_devices(path: Path) -> list[Device]:
    """The phones in `path` (all of them, idle ones too); [] when there is no file.

    Raises:
        DevicesFileError: The file exists but can't be read or isn't in the expected shape.
    """
    # No file is no phones; a file that can't be read or isn't ours is an error, never "no phones".
    try:
        payload = json.loads(read_bytes_retrying(path))
    except FileNotFoundError:
        return []
    except (OSError, ValueError, RecursionError) as error:
        raise DevicesFileError(
            f"the paired phones' file can't be read ({type(error).__name__})"
        ) from error
    records = payload.get(DEVICES_KEY) if isinstance(payload, dict) else None
    if not isinstance(records, list):
        raise DevicesFileError("the paired phones' file isn't in the expected shape")
    return [device for device in map(_device, records) if device is not None]


def _device(record: Any) -> Device | None:
    # A hand-edited or damaged entry is dropped rather than trusted.
    if not isinstance(record, dict):
        return None
    label, digest = record.get("label"), record.get("digest")
    paired_at, last_used_at = record.get("paired_at"), record.get("last_used_at")
    if not (isinstance(label, str) and isinstance(digest, str)):
        return None
    if not all(isinstance(value, int | float) for value in (paired_at, last_used_at)):
        return None
    return Device(label, digest, float(paired_at), float(last_used_at))


def save_devices(path: Path, devices: list[Device]) -> None:
    """Replace `path` atomically with `devices`.

    Raises:
        DevicesFileError: The file couldn't be written.
    """
    records = [asdict(device) for device in devices]
    try:
        # Owner-only: the temp file inherits the locked .state folder's access.
        ensure_state_dir(path.parent)
        write_json_atomic(path, {DEVICES_KEY: records})
    except (OSError, StateFileError) as error:
        raise DevicesFileError(f"the paired phones' file couldn't be written ({error})") from error

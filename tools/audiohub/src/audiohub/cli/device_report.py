"""The JSON form of `audiohub devices`: devices plus what each configured spec resolves to.

Used by `audiohub devices --json` (and through it the console's audiohub page). Unlike
the text form, an unresolved configured device is data here (`error`, `fallback`), not
an exit code.
"""

from collections.abc import Sequence
from typing import TYPE_CHECKING

from audiohub.cli.commands.devices import (
    device_direction,
    has_only_hidden_bluetooth,
    hostapis_to_show,
)
from audiohub.config import Settings

if TYPE_CHECKING:
    from audiohub.audio import DeviceInfo, DeviceKind

# audiohub.audio (sounddevice, numpy) is imported inside the functions that use it,
# as devices.py does, so importing the command registry stays fast.


def device_report(devices: Sequence["DeviceInfo"], settings: Settings) -> dict:
    """Build the JSON object `audiohub devices --json` prints.

    Args:
        devices: The current device snapshot.
        settings: Supplies the configured input and output device specs.

    Returns:
        {"devices", "configured": {"input", "output"}, "bluetooth_hint"}: the shown host
        APIs' devices, how each configured spec resolved, and whether a Bluetooth headset
        appears only under hidden host APIs.
    """
    from audiohub.audio import bluetooth_hints

    hints = bluetooth_hints(devices)
    shown = hostapis_to_show(devices, False)
    return {
        "devices": [
            _device_json(device, hints.get(device.index))
            for hostapi in shown
            for device in devices
            if device.hostapi == hostapi
        ],
        "configured": {
            "input": _configured_json("input", settings.audio.input_device, devices),
            "output": _configured_json("output", settings.audio.output_device, devices),
        },
        "bluetooth_hint": has_only_hidden_bluetooth(devices, hints),
    }


def _device_json(device: "DeviceInfo", hint: str | None) -> dict:
    return {
        "index": device.index,
        "name": device.name,
        "hostapi": device.hostapi,
        "kind": device_direction(device),
        "default_input": device.is_default_input,
        "default_output": device.is_default_output,
        "hint": hint,
    }


def _ref_json(index: int | None, devices: Sequence["DeviceInfo"]) -> dict | None:
    """The {index, name, hostapi} of a device, or None for the system default."""
    if index is None:
        return None
    device = next(device for device in devices if device.index == index)
    return {"index": device.index, "name": device.name, "hostapi": device.hostapi}


def _configured_json(
    kind: "DeviceKind", spec: str | int | None, devices: Sequence["DeviceInfo"]
) -> dict:
    from audiohub.audio import DeviceNotFoundError, is_auto, pick_auto_device, resolve_device

    auto = is_auto(spec)
    answer = {"spec": spec, "is_auto": auto, "error": None, "fallback": None}
    try:
        index = pick_auto_device(kind, list(devices)) if auto else resolve_device(spec, kind)
    except DeviceNotFoundError as error:
        # Streams fall back to auto, so say what auto picks (None: the system default).
        fallback = pick_auto_device(kind, list(devices))
        return answer | {
            "resolved": None,
            "system_default": False,
            "error": str(error),
            "fallback": _ref_json(fallback, devices),
        }
    return answer | {"resolved": _ref_json(index, devices), "system_default": index is None}

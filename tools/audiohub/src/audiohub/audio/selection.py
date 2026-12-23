"""Picks the device a stream opens: `auto`, a named device, or a fallback.

`auto` (or None) means the most recently connected Bluetooth headset that has
an endpoint of the wanted kind, else the system default. A named device that
isn't present falls back the same way, with a logged note. Streams look the
device up each time they open, so a headset that connects, disconnects or
reconnects is followed on the next open. On Linux `auto` is always the system
default, which WirePlumber itself moves to a newly connected headset.
"""

import logging

from audiohub.audio import devices as device_module
from audiohub.audio.device_names import HANDS_FREE, bluetooth_hints, device_label
from audiohub.audio.devices import (
    PREFERRED_HOSTAPIS,
    DeviceInfo,
    DeviceKind,
    DeviceNotFoundError,
    list_devices,
    resolve_device,
)
from audiohub.audio.pipewire import PactlError

logger = logging.getLogger(__name__)

AUTO = "auto"

# Headset labels in the order they were first seen connected, oldest first.
# Windows gives no connect time, so "last-connected" is the newest label to
# appear since the hub started (new labels are added in device-index order).
_arrival_order: list[str] = []


def is_auto(spec: str | int | None) -> bool:
    """Whether a device spec means "pick for me" (None or "auto")."""
    return spec is None or (isinstance(spec, str) and spec.strip().casefold() == AUTO)


def pick_auto_device(kind: DeviceKind, devices: list[DeviceInfo] | None = None) -> int | None:
    """Return the last-connected Bluetooth headset's device index, or None for the system default.

    Args:
        kind: "input" or "output".
        devices: A device snapshot; None lists the current devices.
    """
    if device_module.USES_PIPEWIRE:
        return None
    devices = list_devices() if devices is None else devices
    hints = bluetooth_hints(devices)
    labels = {device_label(device.name) for device in devices if device.index in hints}
    labels.discard("")
    _arrival_order[:] = [label for label in _arrival_order if label in labels]
    new_labels = sorted(
        labels - set(_arrival_order),
        key=lambda label: min(
            device.index for device in devices if device_label(device.name) == label
        ),
    )
    _arrival_order.extend(new_labels)
    for label in reversed(_arrival_order):
        candidates = [
            device
            for device in devices
            if device.supports(kind)
            and device.hostapi in PREFERRED_HOSTAPIS
            and device.index in hints
            and device_label(device.name) == label
        ]
        if candidates:
            # Output prefers the stereo endpoint over the mono Hands-Free one when both exist.
            best = min(
                candidates,
                key=lambda d: (
                    kind == "output" and hints[d.index] == HANDS_FREE,
                    PREFERRED_HOSTAPIS.index(d.hostapi),
                    d.index,
                ),
            )
            return best.index
    return None


def select_device(spec: str | int | None, kind: DeviceKind) -> int | None:
    """Resolve a device spec to a PortAudio index, falling back instead of failing.

    Args:
        spec: None or "auto", a name substring, or a device index.
        kind: "input" or "output".

    Returns:
        The device index, or None for the system default.
    """
    if is_auto(spec):
        return pick_auto_device(kind)
    try:
        return resolve_device(spec, kind)
    except (DeviceNotFoundError, PactlError) as error:
        fallback = pick_auto_device(kind)
        where = "the system default" if fallback is None else f"device {fallback}"
        logger.warning("%s; using %s instead", error, where)
        return fallback

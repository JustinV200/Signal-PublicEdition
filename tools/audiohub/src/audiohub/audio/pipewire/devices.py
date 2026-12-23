"""The Linux device list: PipeWire's sinks and sources, read through pactl.

PortAudio on Linux only sees ALSA, where one PCM named "pipewire" stands for
the whole sound server. So devices are listed from the server itself, and
`streams.py` opens that PCM aimed at the chosen device's `node`.
"""

from typing import Any

from audiohub.audio.device_names import BLUETOOTH, HANDS_FREE
from audiohub.audio.devices import PIPEWIRE_HOSTAPI, DeviceInfo, DeviceKind
from audiohub.audio.pipewire.pactl import PactlError, list_objects, read_json

# PipeWire names every Bluetooth node "bluez_input..." or "bluez_output...".
_BLUETOOTH_PREFIX = "bluez_"
# A Bluetooth node's profile starts with this while the headset is in call mode.
_HEADSET_PROFILE_PREFIX = "headset"


def list_pipewire_devices() -> list[DeviceInfo]:
    """Return every PipeWire output and input, without the sinks' monitor sources.

    The index is pactl's and the name is the node's description.

    Raises:
        PactlError: If pactl can't be run or reports something unexpected.
    """
    info = read_json("info")
    try:
        outputs = [
            _device(sink, "output", info["default_sink_name"]) for sink in list_objects("sinks")
        ]
        inputs = [
            _device(source, "input", info["default_source_name"])
            for source in list_objects("sources")
            if not source.get("monitor_source")
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise PactlError(f"pactl reported a device without {error}") from error
    return outputs + inputs


def _device(raw: dict[str, Any], kind: DeviceKind, default_node: str) -> DeviceInfo:
    # e.g. "s32le 2ch 48000Hz"
    _, channel_text, rate_text = raw["sample_specification"].split()
    channels = int(channel_text.removesuffix("ch"))
    node = raw["name"]
    is_default = node == default_node
    return DeviceInfo(
        index=raw["index"],
        name=raw.get("description") or node,
        hostapi=PIPEWIRE_HOSTAPI,
        max_input_channels=channels if kind == "input" else 0,
        max_output_channels=channels if kind == "output" else 0,
        default_samplerate=float(rate_text.removesuffix("Hz")),
        is_default_input=is_default and kind == "input",
        is_default_output=is_default and kind == "output",
        node=node,
        hint=_bluetooth_hint(node, raw.get("properties") or {}),
    )


def _bluetooth_hint(node: str, properties: dict[str, Any]) -> str | None:
    if not node.startswith(_BLUETOOTH_PREFIX):
        return None
    profile = str(properties.get("api.bluez5.profile", ""))
    return HANDS_FREE if profile.startswith(_HEADSET_PROFILE_PREFIX) else BLUETOOTH

"""Public API of audiohub.audio: devices, microphone, speaker, resampling, ducking.

Other packages import audio features from here only.
"""

from audiohub.audio.device_names import BLUETOOTH, HANDS_FREE, bluetooth_hints
from audiohub.audio.devices import (
    PREFERRED_HOSTAPIS,
    DeviceInfo,
    DeviceKind,
    DeviceNotFoundError,
    list_devices,
    resolve_device,
)
from audiohub.audio.ducking import Ducker, list_session_process_names
from audiohub.audio.framing import FrameChunker
from audiohub.audio.microphone import Microphone
from audiohub.audio.pipewire import PactlError
from audiohub.audio.resample import StreamResampler, resample
from audiohub.audio.selection import is_auto, pick_auto_device, select_device
from audiohub.audio.speaker import Speaker
from audiohub.audio.streams import AudioStreamError

__all__ = [
    "BLUETOOTH",
    "HANDS_FREE",
    "PREFERRED_HOSTAPIS",
    "AudioStreamError",
    "DeviceInfo",
    "DeviceKind",
    "DeviceNotFoundError",
    "Ducker",
    "FrameChunker",
    "Microphone",
    "PactlError",
    "Speaker",
    "StreamResampler",
    "bluetooth_hints",
    "is_auto",
    "list_devices",
    "list_session_process_names",
    "pick_auto_device",
    "resample",
    "resolve_device",
    "select_device",
]

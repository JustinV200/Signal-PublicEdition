"""Open, start and close the mono PortAudio streams used by Microphone and Speaker.

Why opening is more than one sounddevice call:
- PortAudio snapshots the device list when it initialises, and Windows
  renumbers devices when a Bluetooth headset reconnects. So each open first
  refreshes PortAudio (only while no audiohub stream is open, because
  Pa_Terminate kills open streams) and then re-resolves the device spec.
- Streams open at the device's reported native rate; audiohub resamples with
  soxr. WASAPI streams also get auto_convert, because a Bluetooth endpoint
  switches to 16 kHz Hands-Free when its mic opens while PortAudio still
  reports the old rate.
- On Linux PortAudio only sees ALSA, so every stream opens the PCM named
  "pipewire", aimed at the chosen device with PIPEWIRE_NODE.
- Every failure becomes AudioStreamError naming the device.
"""

import contextlib
import os
import threading
from collections.abc import Callable, Iterator
from typing import Any

import sounddevice as sd

from audiohub.audio import devices as device_module
from audiohub.audio.devices import WASAPI_HOSTAPI, DeviceKind, list_devices
from audiohub.audio.pipewire import PactlError
from audiohub.audio.selection import select_device

# All audiohub audio is mono float32. PortAudio up/down-mixes mono to the
# endpoint's channel count itself.
STREAM_CHANNELS = 1
STREAM_DTYPE = "float32"
# The ALSA PCM (from pipewire-alsa) that reaches the sound server, and the
# environment variable it reads, while a stream is constructed, to pick a node.
PIPEWIRE_PCM = "pipewire"
PIPEWIRE_NODE_ENV = "PIPEWIRE_NODE"

# Guards _open_streams and the refresh-then-open sequence.
_streams_lock = threading.Lock()
# Streams opened here and not yet closed; refreshing PortAudio would kill them.
_open_streams: set[Any] = set()
# Completed device-list refreshes; see `rescan_count`.
_rescan_count = 0


class AudioStreamError(RuntimeError):
    """Raised when a sound device can't be opened, started or kept playing."""


def open_mono_stream(
    kind: DeviceKind,
    device_spec: str | int | None,
    callback: Callable[..., None],
    finished_callback: Callable[[], None] | None = None,
) -> sd.InputStream | sd.OutputStream:
    """Resolve a device spec and create (but don't start) a mono float32 stream.

    Release the stream with `close_stream`, not `stream.close()`.

    Args:
        kind: "input" for an InputStream, "output" for an OutputStream.
        device_spec: "auto" or None, a name substring, or a device index.
        callback: The PortAudio callback. It runs on PortAudio's audio thread.
        finished_callback: Called on the audio thread once the stream stops.
            It must return None.

    Returns:
        The opened stream. Its `samplerate` attribute is the native rate.

    Raises:
        AudioStreamError: If PortAudio can't be refreshed or refuses the device.
    """
    with _streams_lock:
        if not _open_streams:
            _refresh_portaudio()
        device_index = select_device(device_spec, kind)
        stream = _create_stream(kind, device_index, callback, finished_callback)
        _open_streams.add(stream)
    return stream


def open_stream_count() -> int:
    """How many streams from `open_mono_stream` are open right now, in any module."""
    with _streams_lock:
        return len(_open_streams)


def rescan_count() -> int:
    """How many times PortAudio's device list has been refreshed in this process.

    A stream opened while another is open sees the old list; comparing this
    count before and after an open tells whether the open saw a fresh one.
    """
    return _rescan_count


def start_stream(stream: sd.InputStream | sd.OutputStream) -> None:
    """Start a stream from `open_mono_stream`, closing it if it won't start.

    Raises:
        AudioStreamError: If PortAudio fails to start the stream.
    """
    try:
        stream.start()
    except sd.PortAudioError as error:
        close_stream(stream)
        raise AudioStreamError(f"could not start the audio stream: {error}") from error


def close_stream(stream: sd.InputStream | sd.OutputStream) -> None:
    """Close a stream from `open_mono_stream`. Closing twice is harmless."""
    with _streams_lock:
        _open_streams.discard(stream)
    # sounddevice ignores errors from closing an already-closed stream.
    stream.close()


def _refresh_portaudio() -> None:
    global _rescan_count
    # sounddevice has no public re-scan; _terminate/_initialize are its own
    # init pair (pinned sounddevice version). Takes about 20 ms here.
    # If an earlier _initialize failed, PortAudio is already terminated
    # (_initialized == 0) and terminating again would fail on every later
    # open, leaving audio dead until restart. So only terminate when needed.
    try:
        if sd._initialized:
            sd._terminate()
        sd._initialize()
        _rescan_count += 1
    except sd.PortAudioError as error:
        raise AudioStreamError(f"could not refresh the sound device list: {error}") from error


def _create_stream(
    kind: DeviceKind,
    device_index: int | None,
    callback: Callable[..., None],
    finished_callback: Callable[[], None] | None,
) -> sd.InputStream | sd.OutputStream:
    stream_class: Any = sd.InputStream if kind == "input" else sd.OutputStream
    try:
        portaudio_index, node = device_index, ""
        if device_module.USES_PIPEWIRE:
            portaudio_index, node = _pipewire_target(device_index)
        device = sd.query_devices(portaudio_index, kind)
        with _aimed_at(node):
            return stream_class(
                device=portaudio_index,
                samplerate=device["default_samplerate"],
                channels=STREAM_CHANNELS,
                dtype=STREAM_DTYPE,
                callback=callback,
                finished_callback=finished_callback,
                extra_settings=_extra_settings(device),
            )
    except (sd.PortAudioError, ValueError, PactlError) as error:
        device_label = "the default device" if device_index is None else f"device {device_index}"
        message = f"could not open {kind} stream on {device_label}: {error}"
        raise AudioStreamError(message) from error


def _pipewire_target(device_index: int | None) -> tuple[int | None, str]:
    """PortAudio's "pipewire" PCM (None if absent) and the chosen device's node ('' for none)."""
    pcm = next((raw["index"] for raw in sd.query_devices() if raw["name"] == PIPEWIRE_PCM), None)
    if device_index is None:
        return pcm, ""
    node = next((d.node for d in list_devices() if d.index == device_index), "")
    return pcm, node


@contextlib.contextmanager
def _aimed_at(node: str) -> Iterator[None]:
    """Set PIPEWIRE_NODE to `node` for the block; '' leaves the environment alone.

    The caller holds `_streams_lock`, so two opens can't see each other's node.
    """
    if not node:
        yield
        return
    previous = os.environ.get(PIPEWIRE_NODE_ENV)
    os.environ[PIPEWIRE_NODE_ENV] = node
    try:
        yield
    finally:
        if previous is None:
            del os.environ[PIPEWIRE_NODE_ENV]
        else:
            os.environ[PIPEWIRE_NODE_ENV] = previous


def _extra_settings(device: dict[str, Any]) -> sd.WasapiSettings | None:
    hostapi_name = sd.query_hostapis(device["hostapi"])["name"]
    return sd.WasapiSettings(auto_convert=True) if hostapi_name == WASAPI_HOSTAPI else None

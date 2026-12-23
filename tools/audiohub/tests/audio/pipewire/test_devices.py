"""Tests for the Linux device list and how streams aim at a PipeWire node (fake pactl)."""

import json
import os

import pytest
import sounddevice as sd

from audiohub.audio import (
    BLUETOOTH,
    HANDS_FREE,
    AudioStreamError,
    bluetooth_hints,
    list_devices,
    streams,
)
from audiohub.audio import devices as device_module
from audiohub.audio.pipewire import pactl
from audiohub.audio.selection import select_device


def node(index, name, description, profile=None, monitor_of=""):
    return {
        "index": index,
        "name": name,
        "description": description,
        "sample_specification": "s32le 2ch 48000Hz",
        "monitor_source": monitor_of,
        "properties": {"api.bluez5.profile": profile} if profile else {},
    }


REPLIES = {
    "info": {"default_sink_name": "alsa_output.a", "default_source_name": "alsa_input.a"},
    "list sinks": [
        node(1, "alsa_output.a", "Built-in Speakers", monitor_of="alsa_output.a.monitor"),
        node(2, "bluez_output.x", "WH-1000XM4", profile="a2dp-sink"),
    ],
    "list sources": [
        node(1, "alsa_output.a.monitor", "Monitor of Speakers", monitor_of="alsa_output.a"),
        node(3, "alsa_input.a", "Built-in Microphone"),
        node(4, "bluez_input.x", "WH-1000XM4", profile="headset-head-unit"),
    ],
}


@pytest.fixture
def pipewire(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(device_module, "USES_PIPEWIRE", True)
    monkeypatch.setattr(pactl, "run_pactl", lambda *a: json.dumps(REPLIES[" ".join(a[2:])]))


def test_lists_outputs_and_inputs_without_monitors(pipewire):
    devices = list_devices()
    assert [(d.index, d.node) for d in devices] == [
        (1, "alsa_output.a"),
        (2, "bluez_output.x"),
        (3, "alsa_input.a"),
        (4, "bluez_input.x"),
    ]
    assert [d.index for d in devices if d.is_default_output] == [1]
    assert [d.index for d in devices if d.is_default_input] == [3]
    assert bluetooth_hints(devices) == {2: BLUETOOTH, 4: HANDS_FREE}
    assert devices[0].name == "Built-in Speakers" and devices[0].default_samplerate == 48000.0


@pytest.fixture
def fake_streams(pipewire, monkeypatch: pytest.MonkeyPatch):
    """A PortAudio with a "pipewire" PCM; records what each stream was built with."""
    table = [{"index": 7, "name": "pipewire", "hostapi": 0, "default_samplerate": 44100.0}]
    built: list[tuple[int | None, str | None]] = []
    failing: list[bool] = []

    class FakeStream:
        def __init__(self, device, **options) -> None:
            built.append((device, os.environ.get("PIPEWIRE_NODE")))
            if failing:
                raise sd.PortAudioError("refused")

        def close(self) -> None:
            pass

    def query_devices(device=None, kind=None):
        return table if kind is None else table[0]

    monkeypatch.delenv("PIPEWIRE_NODE", raising=False)
    monkeypatch.setattr(sd, "query_devices", query_devices)
    monkeypatch.setattr(sd, "query_hostapis", lambda index: {"name": "ALSA"})
    monkeypatch.setattr(sd, "OutputStream", FakeStream)
    monkeypatch.setattr(streams, "_refresh_portaudio", lambda: None)
    return built, failing


def test_a_named_device_is_opened_through_the_pipewire_pcm(fake_streams):
    built, failing = fake_streams
    streams.close_stream(streams.open_mono_stream("output", "wh-1000", lambda *a: None))
    assert built == [(7, "bluez_output.x")]
    failing.append(True)
    with pytest.raises(AudioStreamError):
        streams.open_mono_stream("output", "wh-1000", lambda *a: None)
    assert "PIPEWIRE_NODE" not in os.environ


def test_auto_leaves_the_stream_on_the_system_default(fake_streams):
    built, _ = fake_streams
    assert select_device("auto", "output") is None
    streams.close_stream(streams.open_mono_stream("output", "auto", lambda *a: None))
    assert built == [(7, None)]

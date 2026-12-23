"""Tests for audiohub.audio.microphone with a fake PortAudio input stream.

The fake stream's callback is driven from a worker thread, as PortAudio does,
so the call_soon_threadsafe hand-off to asyncio is exercised for real.
"""

import asyncio
import threading

import numpy as np
import pytest
import sounddevice as sd

from audiohub.audio import AudioStreamError, Microphone
from audiohub.audio import devices as device_module
from audiohub.audio import microphone as microphone_module

BLOCK_SAMPLES = 480


class FakeInputStream:
    # Tests monkeypatch this to make start() fail.
    start_error: Exception | None = None
    is_list_stale = False
    other_open = False  # pretend the speaker holds a stream open
    gate: threading.Event | None = None  # when set, opening blocks until it is released
    scans = 0

    def __init__(self, callback, samplerate: float, device_spec) -> None:
        self.callback = callback
        self.samplerate = samplerate
        self.device_spec = device_spec
        self.is_started = False
        self.is_closed = False

    def start(self) -> None:
        if self.start_error is not None:
            raise self.start_error
        self.is_started = True

    def close(self) -> None:
        self.is_closed = True

    def feed(self, block_count: int, value: float = 0.0) -> None:
        for _ in range(block_count):
            indata = np.full((BLOCK_SAMPLES, 1), value, dtype=np.float32)
            self.callback(indata, BLOCK_SAMPLES, None, None)


@pytest.fixture
def streams(monkeypatch: pytest.MonkeyPatch) -> list[FakeInputStream]:
    opened: list[FakeInputStream] = []

    def open_fake(kind, device_spec, callback, finished_callback=None):
        assert kind == "input"
        if not FakeInputStream.is_list_stale:  # opening beside another stream sees the old list
            FakeInputStream.scans += 1
        stream = FakeInputStream(callback, samplerate=48000.0, device_spec=device_spec)
        opened.append(stream)
        if FakeInputStream.gate is not None and len(opened) > 1:
            FakeInputStream.gate.wait(2.0)
        return stream

    monkeypatch.setattr(microphone_module, "open_mono_stream", open_fake)
    # No endpoint changes unless a test says so (None would also skip the follower).
    monkeypatch.setattr(microphone_module, "endpoint_fingerprint", lambda: frozenset({"a"}))
    monkeypatch.setattr(microphone_module, "DEVICE_RECHECK_S", 0.01)
    monkeypatch.setattr(microphone_module, "rescan_count", lambda: FakeInputStream.scans)
    monkeypatch.setattr(FakeInputStream, "is_list_stale", False)
    monkeypatch.setattr(FakeInputStream, "other_open", False)
    monkeypatch.setattr(
        microphone_module, "open_stream_count", lambda: 1 + FakeInputStream.other_open
    )
    return opened


async def collect(mic: Microphone) -> list[np.ndarray]:
    return [frame async for frame in mic.frames()]


@pytest.mark.asyncio
async def test_frames_are_exact_size_at_the_native_rate(streams):
    mic = Microphone(frame_samples=512, target_rate=48000)
    async with mic:
        # 32 blocks x 480 = 15360 samples = exactly 30 frames of 512.
        await asyncio.to_thread(streams[0].feed, 32)
    frames = await collect(mic)
    assert len(frames) == 30
    assert all(frame.shape == (512,) and frame.dtype == np.float32 for frame in frames)


@pytest.mark.asyncio
async def test_frames_are_resampled_to_the_target_rate(streams):
    mic = Microphone(frame_samples=512, target_rate=16000)
    async with mic:
        await asyncio.to_thread(streams[0].feed, 100)  # one second at 48 kHz
    frames = await collect(mic)
    # About 16000 samples / 512 = 31 frames, minus soxr's filter delay.
    assert 29 <= len(frames) <= 31


@pytest.mark.asyncio
async def test_paused_microphone_drops_audio(streams):
    mic = Microphone(frame_samples=480, target_rate=48000)
    async with mic:
        await asyncio.to_thread(streams[0].feed, 2, 1.0)
        mic.paused = True
        await asyncio.to_thread(streams[0].feed, 5, 2.0)
        mic.paused = False
        await asyncio.to_thread(streams[0].feed, 1, 3.0)
    assert [frame[0] for frame in await collect(mic)] == [1.0, 1.0, 3.0]


@pytest.mark.asyncio
async def test_exit_closes_the_stream_and_ends_iteration(streams):
    mic = Microphone()
    async with mic:
        assert streams[0].is_started
    assert streams[0].is_closed
    assert await collect(mic) == []


@pytest.mark.asyncio
async def test_failed_start_closes_the_stream_and_raises(streams, monkeypatch):
    monkeypatch.setattr(FakeInputStream, "start_error", sd.PortAudioError("Device unavailable"))
    with pytest.raises(AudioStreamError, match="Device unavailable"):
        async with Microphone():
            pytest.fail("the body must not run")
    assert streams[0].is_closed


@pytest.mark.asyncio
async def test_follower_reopens_only_on_a_change_and_survives_a_failed_reopen(streams, monkeypatch):
    fingerprint = {"now": frozenset({"a"})}
    monkeypatch.setattr(microphone_module, "endpoint_fingerprint", lambda: fingerprint["now"])
    mic = Microphone(frame_samples=480, target_rate=48000)
    async with mic:
        await asyncio.sleep(0.1)
        assert len(streams) == 1  # unchanged: no reopen

        monkeypatch.setattr(FakeInputStream, "start_error", sd.PortAudioError("busy"))
        fingerprint["now"] = frozenset({"a", "headset"})
        await asyncio.sleep(0.1)  # the reopen fails, and keeps being retried
        monkeypatch.setattr(FakeInputStream, "start_error", None)
        # While the speaker holds a stream open the mic is left alone.
        monkeypatch.setattr(FakeInputStream, "other_open", True)
        await asyncio.sleep(0.1)
        held_count = len(streams)
        await asyncio.sleep(0.1)
        assert len(streams) == held_count
        monkeypatch.setattr(FakeInputStream, "other_open", False)
        # A chime that opens mid-swap leaves a stale list: the change is retried.
        monkeypatch.setattr(FakeInputStream, "is_list_stale", True)
        await asyncio.sleep(0.1)
        stale_count = len(streams)
        await asyncio.sleep(0.1)
        assert len(streams) > stale_count
        monkeypatch.setattr(FakeInputStream, "is_list_stale", False)
        await asyncio.sleep(0.1)
        assert streams[0].is_closed and streams[-1].is_started and not streams[-1].is_closed
        count = len(streams)
        await asyncio.sleep(0.1)
        assert len(streams) == count  # recovered, so no more reopens


@pytest.mark.asyncio
async def test_exit_during_a_reopen_closes_the_new_stream(streams, monkeypatch):
    fingerprint = {"now": frozenset({"a"})}
    monkeypatch.setattr(microphone_module, "endpoint_fingerprint", lambda: fingerprint["now"])
    gate = threading.Event()
    monkeypatch.setattr(FakeInputStream, "gate", gate)
    async with Microphone(frame_samples=480, target_rate=48000):
        await asyncio.sleep(0.05)  # let the follower note the starting endpoints
        fingerprint["now"] = frozenset({"a", "headset"})
        while len(streams) < 2:  # the swap is now stuck opening the new stream
            await asyncio.sleep(0.005)
        asyncio.get_running_loop().call_later(0.05, gate.set)
    assert len(streams) == 2 and all(stream.is_closed for stream in streams)


@pytest.mark.asyncio
async def test_a_failed_first_endpoint_check_does_not_stop_the_follower(streams, monkeypatch):
    # Regression: the first check raising was taken for "not Windows" and ended the follower.
    calls = {"count": 0}

    def flaky_fingerprint():
        calls["count"] += 1
        if calls["count"] == 1:
            raise OSError("COM hiccup")
        return frozenset({"a"}) if calls["count"] < 5 else frozenset({"a", "headset"})

    monkeypatch.setattr(microphone_module, "endpoint_fingerprint", flaky_fingerprint)
    async with Microphone(frame_samples=480, target_rate=48000):
        await asyncio.sleep(0.2)
    assert len(streams) == 2 and streams[0].is_closed


@pytest.mark.asyncio
async def test_a_persistent_follower_failure_logs_once_then_reports_recovery(
    streams, monkeypatch, caplog
):
    fingerprint = {"now": frozenset({"a"})}
    monkeypatch.setattr(microphone_module, "endpoint_fingerprint", lambda: fingerprint["now"])
    caplog.set_level("INFO")
    async with Microphone(frame_samples=480, target_rate=48000):
        await asyncio.sleep(0.05)
        monkeypatch.setattr(FakeInputStream, "start_error", sd.PortAudioError("service down"))
        fingerprint["now"] = frozenset({"a", "headset"})
        await asyncio.sleep(0.15)  # many failing polls
        errors = [r for r in caplog.records if r.levelname == "ERROR"]
        assert len(errors) == 1
        monkeypatch.setattr(FakeInputStream, "start_error", None)
        await asyncio.sleep(0.1)
    assert any("recovered" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_an_auto_mic_on_pipewire_has_no_device_follower(streams, monkeypatch):
    # The sound server moves the stream itself, so polling would only cause gaps.
    checks: list[int] = []
    monkeypatch.setattr(microphone_module, "endpoint_fingerprint", lambda: checks.append(1))
    monkeypatch.setattr(device_module, "USES_PIPEWIRE", True)
    async with Microphone("auto"):
        await asyncio.sleep(0.05)
    assert checks == [] and len(streams) == 1

"""Tests for the Linux ducking backend and Ducker on top of it, with a fake pactl."""

import contextlib
import json

import pytest

from audiohub.audio.ducking import Ducker, pulse_sessions
from audiohub.audio.ducking import ducker as ducking_module
from audiohub.audio.ducking import fade as fade_module
from audiohub.audio.pipewire import PactlError, pactl
from audiohub.config import DuckingSettings

from .conftest import HubDied


class FakeServer:
    """The sink inputs pactl reports; volume changes are applied to them."""

    def __init__(self) -> None:
        self.streams: list[dict] = []
        self.added = 0
        # Set calls still to succeed before `interruption` happens to the next one.
        self.sets_left: int | None = None
        self.interruption: BaseException | None = None

    def add(self, properties: dict, *values: int) -> dict:
        volume = {f"channel{i}": {"value": value} for i, value in enumerate(values)}
        self.added += 1
        stream = {"index": self.added, "volume": volume, "properties": properties}
        self.streams.append(stream)
        return stream

    def interrupt_after(self, sets: int, interruption: BaseException) -> None:
        self.sets_left, self.interruption = sets, interruption

    def run_pactl(self, *args: str) -> str:
        if args[0] == "-f":
            return json.dumps(self.streams)
        _, index, *values = args
        if self.sets_left == 0:
            self.sets_left = None
            if isinstance(self.interruption, PactlError):
                self.streams.clear()  # the app left
            raise self.interruption
        if self.sets_left is not None:
            self.sets_left -= 1
        stream = next((s for s in self.streams if s["index"] == int(index)), None)
        if stream is None:
            raise PactlError("no such stream")
        for channel, value in zip(stream["volume"].values(), values, strict=True):
            channel["value"] = int(value)
        return ""


def levels(stream: dict) -> list[int]:
    return [channel["value"] for channel in stream["volume"].values()]


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> FakeServer:
    fake = FakeServer()
    monkeypatch.setattr(pactl, "run_pactl", fake.run_pactl)  # listing
    monkeypatch.setattr(pulse_sessions, "run_pactl", fake.run_pactl)  # setting
    monkeypatch.setattr(ducking_module, "find_sessions", pulse_sessions.find_sessions)
    monkeypatch.setattr(ducking_module, "com_initialized", contextlib.nullcontext)
    monkeypatch.setattr(fade_module.time, "sleep", lambda seconds: None)
    return fake


@pytest.mark.parametrize(
    ("properties", "is_match"),
    [
        ({"application.process.binary": "spotify"}, True),
        ({"application.process.binary": "/opt/spotify/Spotify"}, True),
        ({"application.name": "Spotify"}, True),
        ({"application.name": "PipeWire ALSA [spotify]"}, True),
        ({"application.process.binary": "chromium", "application.name": "Chromium"}, False),
        ({}, False),
    ],
)
def test_streams_are_matched_by_any_of_their_names(server, properties, is_match):
    server.add(properties, 65536, 65536)
    assert bool(pulse_sessions.find_sessions(["Spotify.exe"])) is is_match


@pytest.mark.parametrize(
    ("level", "volumes"),
    [
        (0.15, [(80000, 40000)]),  # unequal channels, above 100%
        (0.15, [(65536, 65536), (26214, 26214)]),  # two streams of one app
        (0.0, [(80000, 40000)]),  # ducked to silence, the balance is still known
    ],
)
def test_every_stream_comes_back_exactly(server, tmp_path, level, volumes):
    streams = [server.add({"application.process.binary": "spotify"}, *v) for v in volumes]
    ducker = Ducker(DuckingSettings(level=level, fade_ms=50), state_path=tmp_path / "d.json")
    ducker.duck()
    loudest = max(max(v) for v in volumes)
    assert [max(levels(s)) for s in streams] == [round(loudest * level)] * len(streams)
    ducker.restore()
    assert [tuple(levels(s)) for s in streams] == volumes


@pytest.mark.parametrize("interruption", [PactlError("gone"), HubDied()])
@pytest.mark.parametrize("fade", ["duck", "restore"])
def test_a_fade_cut_short_is_restored_later(server, tmp_path, fade, interruption):
    spotify = {"application.process.binary": "spotify"}
    stream = server.add(spotify, 80000, 40000)
    settings = DuckingSettings(level=0.0, fade_ms=250)
    ducker = Ducker(settings, state_path=tmp_path / "d.json")
    if fade == "restore":
        ducker.duck()
    server.interrupt_after(3, interruption)
    with contextlib.suppress(HubDied):
        getattr(ducker, fade)()
    part_way = levels(stream)
    assert part_way not in ([80000, 40000], [0, 0])
    if isinstance(interruption, PactlError):
        # The app comes back as the sound server saved it: a new stream, part way down.
        stream = server.add(spotify, *part_way)
        ducker.duck()
        ducker.restore()
    else:
        Ducker(settings, state_path=tmp_path / "d.json")  # the next hub
    assert levels(stream) == [80000, 40000]

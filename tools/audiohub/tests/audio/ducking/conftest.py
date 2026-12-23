"""A fake sound server for the ducking tests: one app whose streams come and go.

Like WirePlumber, it starts a new stream at the level last set on the app.
Actions can be armed to happen in the middle of a fade, and listings to fail.
"""

import contextlib
from collections.abc import Callable

import pytest

from audiohub.audio import Ducker
from audiohub.audio.ducking import ducker as ducking_module
from audiohub.audio.ducking import fade as fade_module
from audiohub.audio.ducking.app_session import AppSession
from audiohub.config import DuckingSettings


class HubDied(BaseException):
    """The process ending: nothing catches it, so the state file stays as written."""


def die(server: "FakeSoundServer") -> None:
    """Armed action: the hub process ends here."""
    raise HubDied


class FakeSoundServer:
    """`streams` maps a stream id to its level."""

    def __init__(self) -> None:
        self.streams: dict[str, float] = {}
        self.stored = 0.8
        self._opened = 0
        self._sets_until_action: int | None = None
        self._action: Callable[[FakeSoundServer], object] | None = None
        self._listings_until_failure: int | None = None

    def open(self) -> str:
        self._opened += 1
        self.streams[str(self._opened)] = self.stored
        return str(self._opened)

    def close(self, stream_id: str) -> None:
        self.streams.pop(stream_id, None)

    def set_by_user(self, stream_id: str, level: float) -> None:
        self.streams[stream_id] = self.stored = level

    def arm(self, sets_before: int, action: Callable[["FakeSoundServer"], object]) -> None:
        """Run `action` just before the set call that follows `sets_before` more."""
        self._sets_until_action, self._action = sets_before, action

    def fail_listing(self, listings_before: int = 0) -> None:
        self._listings_until_failure = listings_before

    def disarm(self) -> None:
        self._sets_until_action = self._listings_until_failure = None

    def find_sessions(self, process_names) -> list[AppSession]:
        if self._listings_until_failure == 0:
            self._listings_until_failure = None
            raise OSError("audio service restarting")
        if self._listings_until_failure is not None:
            self._listings_until_failure -= 1
        return [
            AppSession("spotify", "spotify", 1, _Volume(self, stream_id), stream_id)
            for stream_id in self.streams
        ]

    def before_set(self) -> None:
        if self._sets_until_action == 0:
            self._sets_until_action = None
            self._action(self)
        elif self._sets_until_action is not None:
            self._sets_until_action -= 1


class _Volume:
    def __init__(self, server: FakeSoundServer, stream_id: str) -> None:
        self._server, self._id = server, stream_id

    def GetMasterVolume(self) -> float:  # noqa: N802 - SessionVolume's name
        if self._id not in self._server.streams:
            raise OSError("stream closed")
        return self._server.streams[self._id]

    def SetMasterVolume(self, level: float, event_context: object) -> None:  # noqa: N802
        self._server.before_set()
        if self._id not in self._server.streams:
            raise OSError("stream closed")
        self._server.streams[self._id] = self._server.stored = level


@pytest.fixture
def sound_server(monkeypatch: pytest.MonkeyPatch) -> FakeSoundServer:
    server = FakeSoundServer()
    monkeypatch.setattr(ducking_module, "find_sessions", server.find_sessions)
    monkeypatch.setattr(ducking_module, "com_initialized", contextlib.nullcontext)
    monkeypatch.setattr(fade_module.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(fade_module, "FADE_STEP_MS", 10)  # 5 steps for a 50 ms fade
    return server


@pytest.fixture
def state_path(tmp_path):
    return tmp_path / "cache" / "ducking.json"


@pytest.fixture
def make_ducker(state_path):
    def build(**overrides) -> Ducker:
        settings = DuckingSettings(**{"level": 0.25, "fade_ms": 50, **overrides})
        return Ducker(settings, state_path=state_path)

    return build

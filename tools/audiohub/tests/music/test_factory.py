"""Tests for audiohub.music.factory: `[music] backend` picks the controller."""

import dataclasses

import pytest

from audiohub.config import MusicSettings
from audiohub.music import (
    AUTO_BACKEND,
    SMTC_BACKEND,
    SPOTIFY_BACKEND,
    FallbackController,
    SmtcController,
    SpotifyController,
    create_controller,
    factory,
)
from audiohub.music.mpris import MprisController


@pytest.mark.parametrize(
    ("platform", "backend", "expected_type"),
    [
        ("win32", AUTO_BACKEND, FallbackController),
        ("win32", SPOTIFY_BACKEND, SpotifyController),
        ("win32", SMTC_BACKEND, SmtcController),
        ("linux", AUTO_BACKEND, FallbackController),
        ("linux", SMTC_BACKEND, MprisController),
    ],
)
def test_backend_setting_picks_the_controller(monkeypatch, platform, backend, expected_type):
    monkeypatch.setattr(factory.sys, "platform", platform)
    settings = MusicSettings(backend=backend)
    assert isinstance(create_controller(settings), expected_type)


def test_unknown_backend_is_a_programming_error():
    # Bypasses config validation, which normally rejects this on load.
    settings = dataclasses.replace(MusicSettings(), backend="winamp")
    with pytest.raises(ValueError, match="winamp"):
        create_controller(settings)

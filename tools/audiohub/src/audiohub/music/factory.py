"""`create_controller`: build the MusicController that `[music] backend` asks for."""

import sys

from audiohub.config import MUSIC_BACKENDS, MusicSettings
from audiohub.music.controller import MusicController
from audiohub.music.fallback import FallbackController
from audiohub.music.smtc import SmtcController
from audiohub.music.spotify import SpotifyController

# The `[music] backend` values, named. Unpacked from config so the two can't
# drift apart; a backend added to MUSIC_BACKENDS fails here until handled.
AUTO_BACKEND, SPOTIFY_BACKEND, SMTC_BACKEND = MUSIC_BACKENDS


def create_controller(music_settings: MusicSettings) -> MusicController:
    """Build the configured music backend. Makes no network or system calls.

    Args:
        music_settings: `backend` picks the controller:
            - "auto": Spotify, falling back to the system's media controls
            - "spotify": Spotify only
            - "smtc": the system's media controls only (the Windows media
              session, or MPRIS on Linux)

    Raises:
        ValueError: For any other backend (config validation prevents this).
    """
    backend = music_settings.backend
    if backend == SPOTIFY_BACKEND:
        return SpotifyController(music_settings)
    if backend == SMTC_BACKEND:
        return _system_controller()
    if backend == AUTO_BACKEND:
        return FallbackController(SpotifyController(music_settings), _system_controller())
    raise ValueError(f"unknown music backend {backend!r}")


def _system_controller() -> MusicController:
    """The system's own media controls: the one place music picks the platform."""
    if sys.platform == "win32":
        return SmtcController()
    from audiohub.music.mpris import MprisController

    return MprisController()

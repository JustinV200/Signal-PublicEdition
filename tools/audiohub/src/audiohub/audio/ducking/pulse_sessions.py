"""Find Linux per-app playback streams (PipeWire "sink inputs") through pactl.

The Linux counterpart of `sessions.py`, with the same three names. A stream is
matched on its program's file name, its application name, or the program named
in "PipeWire ALSA [name]"; case and a trailing ".exe" are ignored, so a config
written for Windows ("Spotify.exe") works here too.

A volume level is the stream's loudest channel, 1.0 being 100%; apps can be
above that. Setting a level scales every channel by `balance`, which is what
was seen when the stream was listed unless Ducker sets the captured one.
"""

import contextlib
import os
import re
from collections.abc import Iterable
from typing import Any

from audiohub.audio.ducking.app_session import AppSession
from audiohub.audio.pipewire import list_objects, run_pactl

# The sound server's integer for 100% volume.
FULL_VOLUME = 65536
_ALSA_NAME = re.compile(r"^PipeWire ALSA \[(?P<name>.*)\]$")

# pactl needs no per-thread setup, unlike COM.
com_initialized = contextlib.nullcontext


class PulseVolume:
    """One stream's volume, shaped like the `SessionVolume` Ducker uses."""

    def __init__(self, index: int, channels: list[int]) -> None:
        loudest = max(channels)
        self._index = index
        # A silent stream has no balance to keep, so its channels are set alike.
        self._listed = tuple(value / loudest if loudest else 1.0 for value in channels)
        # Each channel relative to the loudest; Ducker reads and replaces it.
        self.balance = self._listed
        self._level = loudest / FULL_VOLUME

    def GetMasterVolume(self) -> float:  # noqa: N802 - SessionVolume's name
        return self._level

    def SetMasterVolume(self, level: float, event_context: Any) -> None:  # noqa: N802
        """Set the loudest channel to `level`. Raises PactlError if the stream is gone."""
        # A balance saved for another channel layout (the app came back
        # changed) can't be applied, so keep this stream's own.
        ratios = self.balance if len(self.balance) == len(self._listed) else self._listed
        values = [str(round(level * FULL_VOLUME * ratio)) for ratio in ratios]
        run_pactl("set-sink-input-volume", str(self._index), *values)
        self._level = level


def find_sessions(process_names: Iterable[str]) -> list[AppSession]:
    """Return the playback streams of any app in `process_names`.

    Raises:
        PactlError: If pactl fails.
    """
    wanted = {_normalize(name) for name in process_names}
    sessions = []
    for stream in list_objects("sink-inputs"):
        name = next((n for n in _stream_names(stream) if _normalize(n) in wanted), None)
        session = None if name is None else _to_app_session(stream, name)
        if session is not None:
            sessions.append(session)
    return sessions


def list_session_process_names() -> list[str]:
    """Return the sorted, de-duplicated program names of every current playback stream.

    Raises:
        PactlError: If pactl fails.
    """
    names = (_stream_names(stream) for stream in list_objects("sink-inputs"))
    return sorted({candidates[0] for candidates in names if candidates})


def _normalize(name: str) -> str:
    return name.casefold().removesuffix(".exe")


def _stream_names(stream: dict[str, Any]) -> list[str]:
    """Every name the stream's app goes by, the program's file name first."""
    properties = stream.get("properties") or {}
    binary = os.path.basename(str(properties.get("application.process.binary", "")))
    application = str(properties.get("application.name", ""))
    alsa = _ALSA_NAME.match(application)
    if alsa:
        application = alsa["name"]
    return [name for name in (binary, application) if name]


def _to_app_session(stream: dict[str, Any], name: str) -> AppSession | None:
    channels = [channel["value"] for channel in (stream.get("volume") or {}).values()]
    if not channels:
        return None  # nothing to turn down
    process_id = str((stream.get("properties") or {}).get("application.process.id", ""))
    return AppSession(
        app_id=_normalize(name),
        process_name=name,
        process_id=int(process_id) if process_id.isdigit() else 0,
        volume=PulseVolume(stream["index"], channels),
        stream_id=str(stream["index"]),
    )

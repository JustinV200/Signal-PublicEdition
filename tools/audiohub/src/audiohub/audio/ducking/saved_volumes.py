"""Persist Ducker's captured volumes so a crash mid-duck can be undone later.

The JSON file maps an app id (which has no process id, so it survives an app
restart) to its volume before ducking and the ducked target, plus what the
platform and the moment call for:

    {"<app id>": {"original": 0.8, "ducked": 0.12,
                  "balance": [1.0, 0.5],
                  "streams": {"<stream id>": {"level": 0.8, "balance": [1.0, 0.5]}},
                  "fading": true}}

`balance` is each channel relative to the loudest (absent where the system
keeps balance itself), `streams` what each stream had, and `fading` is set
while a fade is moving the volume. All three are optional.

Ducker writes the file before any fade starts and removes entries once
they're restored (see ducker.py for when leftovers are recovered).

Persistence is a safety net, so file errors are logged and never stop ducking.
"""

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

TEMP_SUFFIX = ".tmp"
# The highest volume (1.0 = 100%) a saved entry may hold. Linux apps can be
# above 100%; anything past this means the file is damaged.
MAX_SAVED_VOLUME = 4.0


@dataclass(frozen=True)
class StreamVolume:
    """A level and, where the system needs it said, the balance of the channels."""

    level: float
    balance: tuple[float, ...] = ()


@dataclass(frozen=True)
class SavedVolume:
    """One app's volume before ducking, and the level ducking faded it to.

    `original` and `balance` are those of its loudest stream; `streams` holds
    each stream's own, keyed by stream id. `is_fading` means a fade was moving
    the volume, so it may be anywhere between the two levels.
    """

    original: float
    ducked: float
    balance: tuple[float, ...] = ()
    streams: dict[str, StreamVolume] = field(default_factory=dict)
    is_fading: bool = False

    def volume_for(self, stream_id: str) -> StreamVolume:
        """What to restore a stream to: its own, or the app's if it is a new one."""
        return self.streams.get(stream_id) or StreamVolume(self.original, self.balance)


def load_saved_volumes(path: Path) -> dict[str, SavedVolume]:
    """Return the saved volumes, keyed by app id ({} if none).

    A file that can't be read or parsed, or holds invalid volumes, is logged,
    deleted (when unparsable), and treated as empty.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError):
        logger.warning("could not read ducking state %s; ignoring it", path, exc_info=True)
        return {}
    volumes = _parse_volumes(text)
    if volumes is None:
        logger.warning("ducking state %s is invalid; deleting it", path)
        delete_saved_volumes(path)
        return {}
    return volumes


def save_volumes(path: Path, volumes: dict[str, SavedVolume]) -> None:
    """Write the volumes atomically (temp file, then rename). Logs on failure."""
    data = {app_id: _to_entry(saved) for app_id, saved in volumes.items()}
    temp_path = path.with_name(path.name + TEMP_SUFFIX)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
        os.replace(temp_path, path)
    except OSError:
        logger.warning("could not save ducking state to %s", path, exc_info=True)


def delete_saved_volumes(path: Path) -> None:
    """Remove the state file if it exists. Logs on failure."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("could not delete ducking state %s", path, exc_info=True)


def _to_entry(saved: SavedVolume) -> dict[str, Any]:
    entry: dict[str, Any] = {"original": saved.original, "ducked": saved.ducked}
    if saved.balance:
        entry["balance"] = list(saved.balance)
    if saved.streams:
        entry["streams"] = {
            stream_id: {"level": volume.level, "balance": list(volume.balance)}
            for stream_id, volume in saved.streams.items()
        }
    if saved.is_fading:
        entry["fading"] = True
    return entry


def _parse_volumes(text: str) -> dict[str, SavedVolume] | None:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    volumes: dict[str, SavedVolume] = {}
    for app_id, entry in data.items():
        saved = _parse_entry(entry)
        if saved is None:
            return None
        volumes[app_id] = saved
    return volumes


def _parse_entry(entry: Any) -> SavedVolume | None:
    if not isinstance(entry, dict):
        return None
    loudest = _parse_stream(entry.get("original"), entry.get("balance", []))
    ducked, is_fading = entry.get("ducked"), entry.get("fading", False)
    raw_streams = entry.get("streams", {})
    if loudest is None or not _is_volume(ducked) or not isinstance(is_fading, bool):
        return None
    if not isinstance(raw_streams, dict):
        return None
    streams = {
        stream_id: _parse_stream(raw.get("level"), raw.get("balance", []))
        for stream_id, raw in raw_streams.items()
        if isinstance(raw, dict)
    }
    if len(streams) != len(raw_streams) or None in streams.values():
        return None
    return SavedVolume(loudest.level, float(ducked), loudest.balance, streams, is_fading)


def _parse_stream(level: Any, balance: Any) -> StreamVolume | None:
    if not _is_volume(level) or not isinstance(balance, list):
        return None
    if not all(_is_volume(ratio, highest=1.0) for ratio in balance):
        return None
    return StreamVolume(float(level), tuple(float(ratio) for ratio in balance))


def _is_volume(value: Any, highest: float = MAX_SAVED_VOLUME) -> bool:
    # NaN fails the range check because every comparison with NaN is False.
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    return is_number and 0.0 <= value <= highest

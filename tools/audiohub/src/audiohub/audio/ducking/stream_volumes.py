"""Reading, matching and setting the volumes of an app's streams, for Ducker.

The balance of the channels travels with the volume control: Linux controls
have a `balance` attribute (channel ratios) that Ducker reads at capture and
sets back before restoring, because a ducked or half-faded stream no longer
shows it. Windows controls have none: setting the level keeps their balance.
"""

import dataclasses
import logging

from audiohub.audio.ducking.app_session import AppSession, SessionVolume
from audiohub.audio.ducking.saved_volumes import SavedVolume, StreamVolume

logger = logging.getLogger(__name__)

# How close (0.0-1.0 scale) a volume must be to a saved level to count as
# "still where ducking left it". The system stores volumes imprecisely.
VOLUME_MATCH_TOLERANCE = 0.01


def capture_volume(sessions: list[AppSession], duck_level: float) -> SavedVolume:
    """Record one app's streams before ducking them.

    Args:
        sessions: The app's current streams (at least one).
        duck_level: The fraction of the loudest stream's volume to duck to.

    Raises:
        COMError | OSError | PactlError: If a volume can't be read.
    """
    volumes = [_read_volume(session.volume) for session in sessions]
    loudest = max(volumes, key=lambda volume: volume.level)
    streams = {
        session.stream_id: volume
        for session, volume in zip(sessions, volumes, strict=True)
        if session.stream_id
    }
    return SavedVolume(loudest.level, loudest.level * duck_level, loudest.balance, streams)


def set_balance(control: SessionVolume, balance: tuple[float, ...]) -> None:
    """Make the next level set on `control` use `balance` (nothing to do if empty)."""
    if balance:
        control.balance = balance


def is_left_ducked(session: AppSession, saved: SavedVolume) -> bool:
    """Whether a stream's volume is still ducking's doing, not the user's.

    That is the ducked level, or, if a fade was running, anywhere between it
    and what the stream had.

    Raises:
        COMError | OSError | PactlError: If the volume can't be read.
    """
    level = session.volume.GetMasterVolume()
    other = saved.volume_for(session.stream_id).level if saved.is_fading else saved.ducked
    low, high = sorted((saved.ducked, other))
    return low - VOLUME_MATCH_TOLERANCE <= level <= high + VOLUME_MATCH_TOLERANCE


def keep_user_levels(sessions: list[AppSession], saved: SavedVolume) -> SavedVolume:
    """Make the level of each stream the user changed the one it is restored to.

    Args:
        sessions: One app's current streams.
        saved: The app's entry.

    Returns:
        `saved`, with those streams' own volumes replaced by what they are at now.

    Raises:
        COMError | OSError | PactlError: If a volume can't be read.
    """
    changed = {
        session.stream_id: _read_volume(session.volume)
        for session in sessions
        if not is_left_ducked(session, saved)
    }
    return dataclasses.replace(saved, streams={**saved.streams, **changed})


def restore_volumes(sessions: list[AppSession], saved: SavedVolume) -> bool:
    """Set each stream back at once, carrying on past failures. True if all succeeded."""
    is_complete = True
    for session in sessions:
        try:
            target = saved.volume_for(session.stream_id)
            set_balance(session.volume, target.balance)
            session.volume.SetMasterVolume(target.level, None)
        except Exception:
            # Keep going so one broken stream doesn't leave the others quiet.
            logger.error("could not set volume of %s", session.process_name, exc_info=True)
            is_complete = False
    return is_complete


def _read_volume(control: SessionVolume) -> StreamVolume:
    return StreamVolume(control.GetMasterVolume(), tuple(getattr(control, "balance", ())))

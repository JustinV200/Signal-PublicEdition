"""`MprisController`: the MusicController backed by the Linux media controls (MPRIS).

The Linux counterpart of `SmtcController`: any player that registers on the
session bus (Spotify, browsers, ...), driven through playerctl. It can only
play, pause, skip and report the current track.
"""

import asyncio
from dataclasses import dataclass

from audiohub.music.controller import SearchKind
from audiohub.music.errors import MusicUnavailable, UnavailableReason, UnsupportedOperation
from audiohub.music.mpris.playerctl import run_playerctl
from audiohub.music.now_playing import MPRIS_SOURCE_PREFIX, NowPlaying

PLAYING = "Playing"
# Separates the fields playerctl prints; titles and names never contain it.
FIELD_SEPARATOR = "\x1f"
NO_PLAYERS_TEXT = "No players found"

# A player updates its status a moment after accepting a pause. Re-read it up
# to this many times, this many seconds apart, before calling it ignored.
PAUSE_CHECK_ATTEMPTS = 3
PAUSE_CHECK_DELAY_S = 0.3

NO_SESSION_MESSAGE = "Nothing on this PC is playing media; open the Spotify app"
NOT_ANSWERING_MESSAGE = "I couldn't ask the media controls what's playing."
VOLUME_UNSUPPORTED_MESSAGE = "I can't set the volume through the system's media controls."
SEARCH_UNSUPPORTED_MESSAGE = "I can't search for music through the system's media controls."
QUEUE_UNSUPPORTED_MESSAGE = "I can't queue music through the system's media controls."


@dataclass(frozen=True)
class _Player:
    """One MPRIS player: playerctl's instance name and its playback status."""

    instance: str
    status: str


class MprisController:
    """Controls Spotify's player if there is one, else a playing one, else the first."""

    async def play(self) -> None:
        """Resume playback. Raises MusicUnavailable if no player or it refuses."""
        await self._command("play", "play")

    async def pause(self) -> None:
        """Pause playback. Music already paused (or stopped) counts as paused.

        Raises:
            MusicUnavailable: No player, it refuses, or it accepts the pause
                but still reports Playing afterwards.
        """
        player = await self._require_player()
        if player.status != PLAYING:
            return
        await self._send(player, "pause", "pause")
        for attempt in range(PAUSE_CHECK_ATTEMPTS):
            code, status, _ = await run_playerctl("-p", player.instance, "status")
            if code != 0 or status.strip() != PLAYING:
                return
            if attempt < PAUSE_CHECK_ATTEMPTS - 1:
                await asyncio.sleep(PAUSE_CHECK_DELAY_S)
        message = f"{player.instance} accepted the pause but is still playing."
        raise MusicUnavailable(message, UnavailableReason.REQUEST_FAILED)

    async def toggle(self) -> None:
        """Toggle play/pause. Raises MusicUnavailable if no player or it refuses."""
        await self._command("play-pause", "play or pause")

    async def next(self) -> None:
        """Skip to the next track. Raises MusicUnavailable if no player or it refuses."""
        await self._command("next", "skip")

    async def previous(self) -> None:
        """Go back a track. Raises MusicUnavailable if no player or it refuses."""
        await self._command("previous", "go back")

    async def now_playing(self) -> NowPlaying | None:
        """Return the player's current media, or None if there's no player or no media.

        Raises:
            MusicUnavailable: If playerctl is missing or doesn't answer.
        """
        player = await self._player()
        if player is None:
            return None
        fields = FIELD_SEPARATOR.join(("{{title}}", "{{artist}}", "{{album}}"))
        code, output, _ = await run_playerctl("-p", player.instance, "metadata", "--format", fields)
        parts = output.removesuffix("\n").split(FIELD_SEPARATOR)
        if code != 0 or len(parts) != 3:
            return None
        title, artist, album = parts
        source = MPRIS_SOURCE_PREFIX + player.instance
        return NowPlaying(title, artist, album, player.status == PLAYING, source)

    async def set_volume(self, percent: int) -> None:
        """Always raises UnsupportedOperation; only Spotify's API sets the volume."""
        raise UnsupportedOperation(VOLUME_UNSUPPORTED_MESSAGE)

    async def search_and_play(self, query: str, kind: SearchKind = "track") -> str:
        """Always raises UnsupportedOperation; MPRIS can't choose what plays."""
        raise UnsupportedOperation(SEARCH_UNSUPPORTED_MESSAGE)

    async def play_liked(self, shuffle: bool | None = None) -> str:
        """Always raises UnsupportedOperation; MPRIS can't choose what plays."""
        raise UnsupportedOperation(SEARCH_UNSUPPORTED_MESSAGE)

    async def queue(self, query: str) -> str:
        """Always raises UnsupportedOperation; MPRIS players don't share their queue."""
        raise UnsupportedOperation(QUEUE_UNSUPPORTED_MESSAGE)

    async def _player(self) -> _Player | None:
        template = f"{{{{playerInstance}}}}{FIELD_SEPARATOR}{{{{status}}}}"
        code, output, errors = await run_playerctl("-a", "status", "--format", template)
        players = [
            _Player(*line.split(FIELD_SEPARATOR, 1))
            for line in output.splitlines()
            if FIELD_SEPARATOR in line
        ]
        if not players:
            if code != 0 and NO_PLAYERS_TEXT not in errors:
                reason = UnavailableReason.REQUEST_FAILED
                raise MusicUnavailable(NOT_ANSWERING_MESSAGE, reason)
            return None
        spotify = (p for p in players if "spotify" in p.instance.casefold())
        playing = (p for p in players if p.status == PLAYING)
        return next(spotify, None) or next(playing, None) or players[0]

    async def _require_player(self) -> _Player:
        player = await self._player()
        if player is None:
            raise MusicUnavailable(NO_SESSION_MESSAGE, UnavailableReason.NO_SESSION)
        return player

    async def _command(self, command: str, action: str) -> None:
        await self._send(await self._require_player(), command, action)

    async def _send(self, player: _Player, command: str, action: str) -> None:
        code, _, _ = await run_playerctl("-p", player.instance, command)
        if code != 0:
            message = f"{player.instance} didn't respond to {action}."
            raise MusicUnavailable(message, UnavailableReason.REQUEST_FAILED)

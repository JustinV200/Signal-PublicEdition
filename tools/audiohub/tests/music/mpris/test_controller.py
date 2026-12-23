"""Tests for audiohub.music.mpris with a fake playerctl (no D-Bus, no players)."""

import asyncio

import pytest

from audiohub.music import MusicUnavailable, UnavailableReason
from audiohub.music.mpris import MprisController
from audiohub.music.mpris import controller as controller_module
from audiohub.music.mpris import playerctl as playerctl_module

pytestmark = pytest.mark.asyncio


class FakePlayerctl:
    """Players by instance name with their status; `obeys` False ignores commands."""

    def __init__(self, players: dict[str, str], obeys: bool = True) -> None:
        self.players = players
        self.obeys = obeys
        self.commands: list[tuple[str, str]] = []

    async def __call__(self, *args: str) -> tuple[int, str, str]:
        if args[0] == "-a":
            lines = [f"{name}\x1f{status}\n" for name, status in self.players.items()]
            return (0, "".join(lines), "") if lines else (1, "", "No players found\n")
        _, name, command, *_ = args
        if command == "status":
            return 0, self.players[name] + "\n", ""
        if command == "metadata":
            return 0, "Babydoll\x1fDominic Fike\x1f\n", ""
        self.commands.append((name, command))
        if command == "pause" and self.obeys:
            self.players[name] = "Paused"
        return 0, "", ""


@pytest.fixture
def use(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(controller_module, "PAUSE_CHECK_DELAY_S", 0)

    def install(fake: FakePlayerctl) -> MprisController:
        monkeypatch.setattr(controller_module, "run_playerctl", fake)
        return MprisController()

    return install


@pytest.mark.parametrize(
    ("players", "chosen"),
    [
        ({"chromium": "Playing", "spotify": "Paused"}, "spotify"),
        ({"vlc": "Paused", "chromium": "Playing"}, "chromium"),
        ({"vlc": "Paused", "mpv": "Stopped"}, "vlc"),
    ],
)
async def test_picks_spotify_then_a_playing_player_then_the_first(use, players, chosen):
    fake = FakePlayerctl(players)
    now = await use(fake).now_playing()
    assert now.source == f"mpris:{chosen}"
    assert now.describe() == "Babydoll by Dominic Fike"
    assert now.is_playing is (players[chosen] == "Playing")


@pytest.mark.parametrize(
    ("status", "obeys", "sent", "is_refused"),
    [("Playing", True, 1, False), ("Paused", True, 0, False), ("Playing", False, 1, True)],
)
async def test_pause_only_a_playing_player_and_confirm_it(use, status, obeys, sent, is_refused):
    fake = FakePlayerctl({"spotify": status}, obeys)
    controller = use(fake)
    if is_refused:
        with pytest.raises(MusicUnavailable, match="still playing"):
            await controller.pause()
    else:
        await controller.pause()
    assert len(fake.commands) == sent


async def test_no_player_is_no_session(use):
    controller = use(FakePlayerctl({}))
    assert await controller.now_playing() is None
    with pytest.raises(MusicUnavailable) as error:
        await controller.play()
    assert error.value.reason is UnavailableReason.NO_SESSION


async def test_a_missing_playerctl_is_backend_missing(monkeypatch):
    async def not_installed(*args, **kwargs):
        raise FileNotFoundError("playerctl")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", not_installed)
    with pytest.raises(MusicUnavailable) as error:
        await MprisController().play()
    assert error.value.reason is UnavailableReason.BACKEND_MISSING


async def test_a_playerctl_that_hangs_is_killed(monkeypatch):
    class HangingProcess:
        returncode = None
        is_killed = False

        async def communicate(self):
            await asyncio.sleep(60)

        def kill(self) -> None:
            self.is_killed = True

        async def wait(self) -> None:
            self.returncode = -9

    process = HangingProcess()

    async def start(*args, **kwargs):
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", start)
    monkeypatch.setattr(playerctl_module, "PLAYERCTL_TIMEOUT_S", 0.01)
    with pytest.raises(MusicUnavailable):
        await playerctl_module.run_playerctl("status")
    assert process.is_killed

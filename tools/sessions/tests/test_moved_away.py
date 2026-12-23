"""While Signal is moving or has moved, the daemon neither serves nor gets started."""

import argparse
import asyncio
import logging

import pytest

from claude_sessions import moved_away
from claude_sessions.cli import local_commands
from claude_sessions.config import Settings
from claude_sessions.ipc import DaemonStartError, ensure_daemon, launcher

UNCLEAR = "because of a move to or from another PC."


@pytest.mark.parametrize(
    ("content", "says"),
    [
        (None, None),
        ('{"v":1,"state":"moving","other":"newpc"}', "while it moves to newpc."),
        ('{"v":1,"state":"moved","other":"newpc"}', ": it has moved to newpc."),
        ('{"v":1,"state":"arriving","other":"oldpc"}', "until the move from oldpc is finished."),
        ("{half a fi", UNCLEAR),
        ('{"v":1,"state":"moving","other":""}', UNCLEAR),
    ],
)
def test_the_daemon_stays_off_while_away(tmp_path, monkeypatch, caplog, content, says):
    if content is not None:
        away = tmp_path / moved_away.AWAY_FILE
        away.parent.mkdir(parents=True)
        away.write_text(content, encoding="utf-8")
    served, spawned = [], []

    async def fake_serve(settings):
        served.append(settings)

    async def not_running(_settings):
        return False

    monkeypatch.setattr("claude_sessions.daemon.serve", fake_serve)
    monkeypatch.setattr(local_commands, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(launcher, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(launcher, "is_daemon_running", not_running)
    monkeypatch.setattr(launcher, "STARTUP_TIMEOUT_S", 0.0)
    settings = Settings(state_dir=tmp_path / "state")

    with caplog.at_level(logging.WARNING):
        # Exit 0 either way, so systemd doesn't restart an away daemon.
        assert local_commands.run_serve(argparse.Namespace(port=None), settings) == 0
    with pytest.raises(DaemonStartError) as error:
        asyncio.run(ensure_daemon(settings, spawn=spawned.append))

    words = moved_away.away_words(tmp_path)
    if says is None:
        assert words is None and served and spawned
        return
    assert says in words and words.endswith("See `fleet status`.")
    assert words in caplog.text and str(error.value) == words
    assert not served and not spawned

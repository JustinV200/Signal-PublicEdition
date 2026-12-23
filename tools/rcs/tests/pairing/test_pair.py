"""Tests for `rcs pair`: the store is locked before gmcli writes to it, and a failed auth stops."""

from pathlib import Path

import pytest
from support.fakes import FakeGmcli, fake_config, make_paths

from rcs_tool.engine import Engine
from rcs_tool.pairing import DaemonRunningError, PairSteps, pair


def _subcommands(gmcli: FakeGmcli) -> list[str]:
    return [argv[-1] for argv in gmcli.calls()]


def test_store_is_locked_before_auth_and_before_the_first_sync(monkeypatch, tmp_path) -> None:
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"auth": {}, "sync": {}})
    paths = make_paths(tmp_path, paired=False)
    # Each step records how many gmcli runs had happened when it ran.
    events: list[tuple[str, int]] = []
    steps = PairSteps(
        lock_store=lambda store: events.append(("lock", len(gmcli.calls()))),
        reset_watermark=lambda: events.append(("reset", len(gmcli.calls()))),
        is_daemon_running=lambda: False,
    )

    exit_code = pair(Engine(fake_config().engine, paths), paths, steps)

    assert exit_code == 0
    assert _subcommands(gmcli) == ["auth", "sync"]
    assert events == [("lock", 0), ("lock", 1), ("reset", 2)]


def test_failed_auth_keeps_its_exit_code_and_the_old_session(monkeypatch, tmp_path) -> None:
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"auth": {"exit": 7}, "sync": {}})
    paths = make_paths(tmp_path)
    paths.session.write_text('{"old": "pairing"}', encoding="utf-8")
    resets: list[bool] = []
    steps = PairSteps(
        lock_store=lambda store: None,
        reset_watermark=lambda: resets.append(True),
        is_daemon_running=lambda: False,
    )

    exit_code = pair(Engine(fake_config().engine, paths), paths, steps)

    assert exit_code == 7
    assert _subcommands(gmcli) == ["auth"]
    assert Path(paths.session).read_text(encoding="utf-8") == '{"old": "pairing"}'
    assert resets == []


def test_pair_refuses_while_the_daemon_runs(monkeypatch, tmp_path) -> None:
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"auth": {}, "sync": {}})
    paths = make_paths(tmp_path)
    locks: list[Path] = []
    steps = PairSteps(
        lock_store=locks.append, reset_watermark=lambda: None, is_daemon_running=lambda: True
    )

    with pytest.raises(DaemonRunningError):
        pair(Engine(fake_config().engine, paths), paths, steps)

    assert gmcli.calls() == []
    assert locks == []

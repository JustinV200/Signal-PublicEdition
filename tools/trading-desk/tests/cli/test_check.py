"""`trading-desk check`: one JSON line; a bad config or a stopped daemon fails with a fix."""

import json
from pathlib import Path

import pytest

from trading_desk.cli.commands import run_check


def test_example_config_loads_and_stopped_daemon_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    example = Path(__file__).parents[2] / "config.example.toml"
    assert run_check(example, tmp_path / "desk.db", tmp_path) == 1  # no api.json
    summary = json.loads(capsys.readouterr().out)
    assert {"words", "fix", "command", "config", "books"} <= summary.keys()
    assert (summary["config"], summary["daemon"]) == ("ok", "down")
    assert summary["command"].endswith("trading-desk run")


def test_bad_config_fails_with_a_json_fix(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("typo_key = 1\n", encoding="utf-8")
    assert run_check(config_path, tmp_path / "desk.db", tmp_path) == 1
    summary = json.loads(capsys.readouterr().out)
    assert summary["words"] == "config error"
    assert "typo_key" in summary["fix"]
    assert not (tmp_path / "desk.db").exists()

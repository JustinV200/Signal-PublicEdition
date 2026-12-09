"""The trading-desk CLI: `books` lists books without their keys; `golive` changes nothing."""

from pathlib import Path

import pytest

from trading_desk.cli import commands, control, main
from trading_desk.config import load_settings


def test_books_lists_books_without_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        '[[books]]\nname = "mybook"\nmode = "live"\nkey_id = "KEYID1"\n'
        'secret_key = "SECRET2"\npot = 100\npreset = "balanced"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(control, "load_settings", lambda _path: load_settings(path))
    monkeypatch.setattr(control, "STATE_DIR", tmp_path)  # no api.json: the daemon is down
    assert main(["books"]) == 0
    out = capsys.readouterr().out
    assert "mybook" in out and "KEYID1" not in out and "SECRET2" not in out


def test_golive_only_prints_steps(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    # It must never reach the daemon or the config: going live is the owner's own step.
    def refuse(*_args: object) -> None:
        raise AssertionError("golive touched the daemon or the config")

    monkeypatch.setattr(commands, "ApiClient", refuse)
    monkeypatch.setattr(commands, "load_settings", refuse)
    assert main(["golive", "aggressive"]) != 0
    assert 'mode = "live"' in capsys.readouterr().out

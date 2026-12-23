"""The trading-desk CLI: `books` lists books without their keys; `golive` changes nothing."""

import json
from pathlib import Path
from typing import Any

import pytest

from trading_desk.api import ApiClientError
from trading_desk.cli import books_json, commands, control, main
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


ROWS = [{"name": "mybook", "mode": "LIVE", "paused": False, "equity": "100"}]


class _FakeClient:
    """An ApiClient whose status() and books() are canned (or raise)."""

    def __init__(self, error: Exception | None) -> None:
        self.error = error

    def status(self) -> dict[str, Any]:
        if self.error:
            raise self.error
        return {"usage_out": True, "stale_sources": ["news"]}

    def books(self) -> dict[str, Any]:
        return {"books": ROWS}


@pytest.mark.parametrize(
    ("error", "source", "extra"),
    [
        (None, "daemon", "usage_out"),
        (ApiClientError("boom"), "config", "daemon_error"),
        (control.DaemonNotRunningError("down"), "config", None),
    ],
)
def test_books_json_without_keys(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: Exception | None,
    source: str,
    extra: str | None,
) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        '[[books]]\nname = "mybook"\nmode = "live"\nkey_id = "KEYID1"\n'
        'secret_key = "SECRET2"\npot = 100\nset_aside = 20\npreset = "balanced"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(books_json, "load_settings", lambda _path: load_settings(path))
    monkeypatch.setattr(books_json, "ApiClient", lambda _dir: _FakeClient(error))
    assert main(["books", "--json"]) == 0
    out = capsys.readouterr().out
    assert "KEYID1" not in out and "SECRET2" not in out
    reply = json.loads(out)  # exactly one JSON line
    assert reply["source"] == source
    if source == "daemon":
        assert reply["books"] == ROWS and reply["stale_sources"] == ["news"]
    else:
        assert reply["books"][0] == {
            "name": "mybook",
            "mode": "LIVE",
            "preset": "balanced",
            "pot": "100",
            "set_aside": "20",
        }
    assert (extra is None) or (extra in reply)


def test_golive_only_prints_steps(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    # It must never reach the daemon or the config: going live is the owner's own step.
    def refuse(*_args: object) -> None:
        raise AssertionError("golive touched the daemon or the config")

    monkeypatch.setattr(commands, "ApiClient", refuse)
    monkeypatch.setattr(commands, "load_settings", refuse)
    assert main(["golive", "aggressive"]) != 0
    assert 'mode = "live"' in capsys.readouterr().out

"""`keyforge check`: the exit code and the last stdout line (JSON), without loading torch."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from keyforge import check
from keyforge.cli import main

_BOTH = ["best_model.pt", "cont_stats.json"]


@pytest.mark.parametrize(
    ("files", "toml", "wtype", "code", "words"),
    [
        (_BOTH, "", "/usr/bin/wtype", 0, "ready: model 0 MB, 1 adapter"),
        (_BOTH, "", None, 1, "wtype not found"),
        (["cont_stats.json"], "", None, 1, "best_model.pt not found"),
        ([], "bogus = 1\n", None, 1, "keyforge.toml: unknown key(s)"),
    ],
)
def test_check_summary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    files: list[str],
    toml: str,
    wtype: str | None,
    code: int,
    words: str,
) -> None:
    # The wtype check is Linux only; run it on every platform.
    monkeypatch.setattr(check, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(check.shutil, "which", lambda _name: wtype)
    model, users = tmp_path / "model", tmp_path / "users"
    model.mkdir()
    (users / "sam").mkdir(parents=True)
    (users / "sam" / "adapter.pt").write_bytes(b"x")
    for name in files:
        (model / name).write_bytes(b"x")
    config = tmp_path / "keyforge.toml"
    config.write_text(toml or f"model_dir = '{model}'\nusers_dir = '{users}'\n", encoding="utf-8")
    monkeypatch.setattr(check, "CONFIG_FILE", config)
    try:
        main(["check"])
        exit_code = 0
    except SystemExit as stop:
        exit_code = stop.code
    assert exit_code == code
    summary = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert summary["words"].startswith(words)
    if toml:
        assert "model_dir" not in summary
    else:
        keys = {"model_dir", "users_dir", "model_files", "tokenizer_cached", "adapters"}
        assert keys <= set(summary) and "output_dir" in summary
        assert summary["adapters"][0]["name"] == "sam"
    assert "torch" not in sys.modules

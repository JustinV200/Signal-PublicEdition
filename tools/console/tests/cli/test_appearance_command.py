"""`console appearance set` writes .state/appearance.json and refuses an unknown theme."""

import json

from signal_console.cli import appearance_command, main


def test_set_writes_the_look_and_keeps_high_contrast_when_not_given(tmp_path, monkeypatch):
    monkeypatch.setattr(appearance_command, "STATE_DIR", tmp_path)

    assert main(["appearance", "set", "flight-deck", "--high-contrast", "on"]) == 0
    assert main(["appearance", "set", "paper"]) == 0

    saved = json.loads((tmp_path / "appearance.json").read_text(encoding="utf-8"))
    assert saved == {"theme": "paper", "highContrast": True}


def test_set_refuses_an_unknown_theme_and_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(appearance_command, "STATE_DIR", tmp_path)

    assert main(["appearance", "set", "phosphor"]) == 1

    assert capsys.readouterr().err  # One line saying why.
    assert not (tmp_path / "appearance.json").exists()

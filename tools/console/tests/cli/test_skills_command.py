"""`console skills propose`: sends the absolute, unresolved folder and prints the server's
answer or its refusal words."""

import io
import urllib.error

import pytest

from signal_console.cli import main
from signal_console.cli.skills import propose_command
from signal_console.local_api import SKILLS_PROPOSE_PATH


@pytest.fixture(autouse=True)
def state_dir(tmp_path, monkeypatch):
    # Never the real .state.
    monkeypatch.setattr(propose_command, "STATE_DIR", tmp_path)


def test_propose_sends_the_absolute_folder_and_prints_the_name(tmp_path, monkeypatch, capsys):
    seen = []

    def fake_post(state, path, body, timeout_s):
        seen.append((path, body))
        return {"name": "x", "fileCount": 2, "replaces": True}

    monkeypatch.setattr(propose_command, "post_local", fake_post)
    monkeypatch.chdir(tmp_path)

    assert main(["skills", "propose", "draft", "--name", "x", "--replace"]) == 0

    out = capsys.readouterr().out
    assert seen == [
        (SKILLS_PROPOSE_PATH, {"folder": str(tmp_path / "draft"), "name": "x", "replace": True})
    ]
    assert "Submitted 'x'" in out
    assert "replaces your installed skill" in out


def test_propose_prints_the_server_refusal(monkeypatch, capsys):
    body = io.BytesIO(b'{"error": "Links aren\'t allowed in a skill"}')

    def refuse(state, path, body_, timeout_s):
        raise urllib.error.HTTPError("http://x", 409, "Conflict", None, body)  # type: ignore[arg-type]

    monkeypatch.setattr(propose_command, "post_local", refuse)

    assert main(["skills", "propose", "draft"]) == 1
    assert "Links aren't allowed" in capsys.readouterr().err

"""`usage health`, setup's check: no reading yet passes, an unreadable state file fails."""

import json
from pathlib import Path

import pytest

from usage import cli


@pytest.mark.parametrize(
    ("content", "code", "words"),
    [
        (None, 0, cli.NO_READING_WORDS),  # a fresh install
        (b'{"five_hour": null}', 0, None),
        (b"\xff\xfe\x00", 1, None),  # there, but not text
    ],
)
def test_health(tmp_path: Path, monkeypatch, capsys, content, code, words) -> None:
    state = tmp_path / "usage.json"
    if content is not None:
        state.write_bytes(content)
    monkeypatch.setattr(cli, "STATE_FILE", state)

    assert cli.main(["health"]) == code

    out = capsys.readouterr().out
    assert (json.loads(out)["words"] if out else None) == words

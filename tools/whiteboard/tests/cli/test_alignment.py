"""`whiteboard fit`: a failed fit prints words, not the daemon's raw JSON."""

import argparse

import pytest

from whiteboard.cli.commands import alignment
from whiteboard.config import Settings


class Connection:
    """A daemon connection whose `fit` answers with `result`."""

    def __init__(self, result: dict) -> None:
        self.result = result

    def call(self, operation):
        return self.result


@pytest.mark.parametrize(
    ("result", "code", "printed"),
    [
        (
            {"ok": False, "error": "board outline not found"},
            1,
            "couldn't fit the board: board outline not found",
        ),
        ({"ok": True, "board_quad": [[0, 0]]}, 0, '{"ok": true, "board_quad": [[0, 0]]}'),
    ],
)
def test_run_fit_words_a_failure(monkeypatch, capsys, result, code, printed) -> None:
    monkeypatch.setattr(alignment, "daemon_connection", lambda args, settings: Connection(result))
    args = argparse.Namespace(mode="auto", quad=None, config=None)
    assert alignment.run_fit(args, Settings()) == code
    assert capsys.readouterr().out.strip() == printed

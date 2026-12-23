"""`whiteboard keynotes`: a running daemon is still synced when writing the keynotes fails."""

import argparse

import pytest

import whiteboard.keynotes
from whiteboard.cli.commands.views import keynotes
from whiteboard.config import Settings


def test_a_failed_write_still_syncs_and_exits_1(monkeypatch: pytest.MonkeyPatch) -> None:
    synced: list[tuple] = []

    class Api:
        def todo(self, *args: object) -> None:
            synced.append(args)

    class Connection:
        def call(self, operation):
            return operation(Api())

    async def fail(*_: object) -> list[str]:
        raise RuntimeError("no Claude CLI")

    monkeypatch.setattr(whiteboard.keynotes, "generate_keynotes", fail)
    monkeypatch.setattr(keynotes, "daemon_connection", lambda *a, **k: Connection())
    assert keynotes.run_keynotes(argparse.Namespace(config=None), Settings()) == 1
    assert synced == [("sync", None)]

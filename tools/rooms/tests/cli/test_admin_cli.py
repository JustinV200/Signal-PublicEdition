"""`rooms admin ...`: how long the CLI waits for the daemon."""

import pytest

from signal_rooms.cli import main
from signal_rooms.cli.commands import admin as admin_command

ROOM = "ef" * 32


@pytest.mark.parametrize("args", [["preview", ROOM, "end"], ["end", ROOM]])
def test_admin_commands_wait_long_enough(monkeypatch, tmp_path, args):
    """The daemon may replay a long log several times before it answers (about 11 s seen)."""
    seen = []

    class FakeClient:
        def __init__(self, state_dir):
            pass

        def call(self, path, body, timeout_s=10.0):
            seen.append((path, body, timeout_s))
            return {}

    monkeypatch.setattr(admin_command, "DaemonClient", FakeClient)
    monkeypatch.setattr(admin_command, "state_dir", lambda: tmp_path)
    assert main(["admin", *args]) == 0
    [(_path, _body, timeout_s)] = seen
    assert timeout_s >= 30

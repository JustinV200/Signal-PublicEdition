"""A made-up PC with rooms state, backed up once through the fake engine, and no tool running."""

import sys

import pytest
from support.pc import Pc, give_room, write

from signal_backup.restore import running


@pytest.fixture
def pc(paths, tmp_path, monkeypatch) -> Pc:
    write(paths.repo_root / "life" / "notes.md", "notes")
    write(paths.repo_root / "life" / "plan.md", "plan")
    write(paths.home / ".claude" / "session.jsonl", "{}")
    write(paths.home / ".claude.json", "{}")
    made = Pc(paths, tmp_path / "drive")
    made.use_fake_restore(monkeypatch)
    monkeypatch.setattr(running, "list_processes", list)
    return made


@pytest.fixture
def rooms_pc(pc):
    """`pc` with rooms files (rooms.key too where it exists), one backup made."""
    live = {
        "identity": write(pc.rooms_state / "identity.json", "my identity"),
        "state": write(pc.rooms_state / "rooms.json", "my rooms"),
        "folder": write(pc.paths.home / "Signal Rooms" / "club" / "minutes.txt", "minutes"),
    }
    if sys.platform != "win32":
        live["key"] = write(pc.paths.home / ".local" / "share" / "signal" / "rooms.key", "my key")
    write(pc.rooms_state / "daemon.json", "a running daemon")
    write(pc.rooms_state / "restore-hold.json", '{"v": 1, "released": ["old"]}')
    assert pc.run().result == "good"
    pc.live = live
    return pc


@pytest.fixture(autouse=True)
def roomy_disk(monkeypatch):
    give_room(monkeypatch)

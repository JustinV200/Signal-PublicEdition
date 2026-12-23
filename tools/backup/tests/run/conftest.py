"""The made-up PC the run tests use."""

import pytest
from support.pc import Pc, give_room, write

from signal_backup.config import load_settings
from signal_backup.parts import pc_id
from signal_backup.restore import source
from signal_backup.run import RunDeps, local_now, run_backup
from signal_backup.run.admin import adopt, setup
from signal_backup.target import open_target


@pytest.fixture
def pc(paths, tmp_path) -> Pc:
    write(paths.repo_root / "life" / "notes.md", "notes")
    write(paths.home / ".claude" / "session.jsonl", "{}")
    return Pc(paths, tmp_path / "drive")


@pytest.fixture(autouse=True)
def roomy_disk(monkeypatch):
    give_room(monkeypatch)


@pytest.fixture
def world(paths, restic, restic_binary, tmp_path, monkeypatch):
    """A made-up PC with a real repo and a folder target."""
    drive = tmp_path / "drive"
    drive.mkdir()
    write(paths.settings_file, f"[target]\nkind = 'folder'\npath = '{drive}'\n")
    write(paths.repo_root / "life" / "notes.md", "first")
    write(paths.home / ".claude" / "session.jsonl", "{}")
    target = open_target("folder", str(drive), pc_id(paths.home), None)
    target.prepare("test-pc")
    monkeypatch.setattr(source, "program_path", lambda paths, name: restic_binary)
    for module in (adopt, setup):
        monkeypatch.setattr(module, "install_engine", lambda paths, name: restic_binary)

    class World:
        def run(self):
            deps = RunDeps(paths, load_settings(paths), restic, self.target, local_now)
            return run_backup(deps, False)

        def remote_snapshots(self):
            return set(self.target.list("snapshots"))

    world = World()
    world.paths, world.restic, world.target = paths, restic, target
    return world

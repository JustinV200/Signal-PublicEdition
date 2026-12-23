"""A made-up PC for the run and restore tests: the fake restic, a folder target and a clock."""

import shutil
from datetime import datetime, timedelta
from pathlib import Path

from support.fake_restic import FakeRestic

from signal_backup.config import load_settings
from signal_backup.key import save_key
from signal_backup.parts import pc_id
from signal_backup.paths import BackupPaths
from signal_backup.restore import rooms, source
from signal_backup.run import RunDeps, RunOutcome, openkey, run_backup
from signal_backup.run.status import read_status
from signal_backup.target import open_target

KEY = "A" * 32


def write(path: Path, text: str = "x") -> Path:
    """Write a text file, making its folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def tree(folder: Path) -> dict[str, bytes]:
    """{relative path: contents} of every file below `folder`."""
    if not folder.is_dir():
        return {}
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def give_room(monkeypatch) -> None:
    """The run wants 5 GB free; a test machine's temp folder may be smaller than that."""
    usage = shutil.disk_usage(Path.home())._replace(free=10**12)
    monkeypatch.setattr(shutil, "disk_usage", lambda path: usage)


class Pc:
    """The paths, a fake engine with its repo made, and a folder target on a made-up drive."""

    def __init__(self, paths: BackupPaths, drive: Path) -> None:
        self.paths = paths
        self.drive = drive
        self.drive.mkdir()
        save_key(paths, KEY)
        self.restic = FakeRestic(paths.repo)
        self.restic.init()
        self.now = datetime(2026, 12, 20, 9, 0).astimezone()
        write(
            paths.settings_file,
            f"[target]\nkind = 'folder'\npath = '{drive}'\n",
        )
        self.target_id = pc_id(paths.home)
        self.target = open_target("folder", str(drive), self.target_id, None)
        self.target.prepare("test-pc")

    def later(self, **delta) -> None:
        self.now += timedelta(**delta)

    def run(self, if_due: bool = False) -> RunOutcome:
        deps = RunDeps(
            self.paths, load_settings(self.paths), self.restic, self.target, lambda: self.now
        )
        return run_backup(deps, if_due)

    @property
    def status(self) -> dict:
        return read_status(self.paths)

    def remote_snapshots(self) -> set[str]:
        return set(self.target.list("snapshots"))

    def use_fake_restore(self, monkeypatch) -> None:
        """Make `restore` read through the fake engine."""
        program = write(self.paths.bin_dir / "restic.exe")
        monkeypatch.setattr(source, "program_path", lambda paths, name: program)
        for module in (source, openkey):
            monkeypatch.setattr(module, "Restic", lambda *args: self.restic)

    @property
    def rooms_state(self) -> Path:
        return rooms.state_dir(self.paths.repo_root)

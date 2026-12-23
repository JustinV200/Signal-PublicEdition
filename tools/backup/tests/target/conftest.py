"""Small made-up repos and both targets, the Proton one over the fake CLI."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

from signal_backup import proc
from signal_backup.engine.repo_files import repo_path
from signal_backup.target import open_target

PC_ID = "0123456789abcdef"
FAKE = Path(__file__).parents[1] / "support" / "fake_proton.py"


class Repo:
    """A folder laid out like a restic repo, with made-up contents."""

    def __init__(self, path: Path, label: str) -> None:
        self.path = path
        path.mkdir()
        (path / "config").write_bytes(f"config of {label}".encode())
        self._count = 0
        self._label = label
        self.add("keys")

    def add(self, kind: str) -> str:
        self._count += 1
        content = f"{self._label} {kind} {self._count} ".encode() * 4
        name = hashlib.sha256(content).hexdigest()
        path = self.file(kind, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return name

    def snapshot(self) -> dict[str, str]:
        """One data, index and snapshot file: {kind: name}."""
        return {kind: self.add(kind) for kind in ("data", "index", "snapshots")}

    def file(self, kind: str, name: str) -> Path:
        return repo_path(self.path, kind, name)


class Remote:
    """A target and a look at what's really in it, past its own listing."""

    def __init__(self, target, pc_folder: Path, home: Path | None) -> None:
        self.target = target
        self.pc = pc_folder
        self.home = home

    def files(self) -> dict[str, bytes]:
        """Every repo file there: {"kind/name": contents}."""
        return {
            path.relative_to(self.pc).as_posix(): path.read_bytes()
            for path in self.pc.rglob("*")
            if path.is_file() and path.suffix != ".txt"
        }

    def control(self, **faults) -> None:
        assert self.home
        (self.home / "control.json").write_text(json.dumps(faults))
        (self.home / "calls.log").write_text("")

    def calls(self) -> list[list[str]]:
        assert self.home
        return [json.loads(x) for x in (self.home / "calls.log").read_text().splitlines()]


@pytest.fixture
def repo(tmp_path) -> Repo:
    made = Repo(tmp_path / "repo", "ours")
    made.snapshot()
    made.snapshot()
    return made


@pytest.fixture
def make_repo(tmp_path):
    return lambda label: Repo(tmp_path / label, label)


@pytest.fixture
def make_remote(tmp_path, monkeypatch):
    """Build a prepared target of one kind: "folder" or "proton"."""
    real_run = proc.run_program

    def run(argv, **options):
        # A .py file can't be started directly on Windows.
        if Path(argv[0]) == FAKE:
            argv = [sys.executable, *argv]
        return real_run(argv, **options)

    monkeypatch.setattr(proc, "run_program", run)

    def make(kind: str) -> Remote:
        if kind == "folder":
            root = tmp_path / "drive-d"
            root.mkdir()
            target = open_target("folder", str(root), PC_ID, None)
            home = None
        else:
            home = tmp_path / "proton"
            for name in ("my-files", "trash"):
                (home / "drive" / name).mkdir(parents=True)
            monkeypatch.setenv("FAKE_PROTON_HOME", str(home))
            target = open_target("proton", "/my-files", PC_ID, FAKE)
            root = home / "drive" / "my-files"
        target.prepare("test-pc")
        return Remote(target, root / "signal-backup" / PC_ID, home)

    return make


@pytest.fixture(params=["folder", "proton"])
def remote(request, make_remote) -> Remote:
    return make_remote(request.param)

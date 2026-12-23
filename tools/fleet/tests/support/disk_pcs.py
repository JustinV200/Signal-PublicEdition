"""Two made-up PCs in temp folders, with real git, moved through the real collect and staging."""

import io
import json
import subprocess
from pathlib import Path

import pytest

from signal_fleet.link.uploads import framed
from signal_fleet.link.wire import decode, encode
from signal_fleet.move import Listing
from signal_fleet.paths import FleetPaths
from signal_fleet.payload import Staging, bundle_path, collect, read_sources, roots_of, source_path
from signal_fleet.place import place_all, prepare, targets

MIGRATION = "m1"
GITIGNORE = (
    ".env\n.scratch/\n*.db*\ntools/*/.state/\ntools/*/*.toml\nlife/private/\n.setup/\n"
    ".claude/settings.local.json\n"
)


def git(folder: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(folder), *args],
        capture_output=True,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return done.stdout.decode("utf-8", "surrogateescape").strip()


def put(path: Path, data: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)
    return path


def files_below(folder: Path) -> dict[str, bytes]:
    """rel -> bytes of every file below `folder`, git's own folders left out."""
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(folder).parts
    }


class Pc:
    def __init__(self, base: Path) -> None:
        self.parent = base / "code"
        self.root = self.parent / "Signal"
        self.home = base / "home"
        self.paths = FleetPaths(self.root, self.home)
        self.gits: list[Path] = []
        self.extras: list[Path] = []
        self.home.mkdir(parents=True)

    def sources(self):
        def part(part_id, path, kind="tree", exclude=(), secret=False):
            return {
                "id": part_id,
                "kind": kind,
                "path": str(path),
                "exists": Path(path).exists(),
                "exclude": [str(item) for item in exclude],
                "secret": secret,
            }

        signal_excludes = [
            self.root / ".git",
            self.root / "tools" / "browser" / ".profile",
            self.root / "tools" / "audiohub" / "models",
            self.root / "tools" / "*" / ".state" / "*.lock",
        ]
        parts = [
            part("signal", self.root, exclude=signal_excludes, secret=True),
            part("claude", self.home / ".claude", secret=True,
                 exclude=[self.home / ".claude" / ".credentials.json"]),
            part("claude-json", self.home / ".claude.json", "file", secret=True),
            part("vault", self.home / "vault", secret=True),
        ]  # fmt: skip
        parts += [
            part(f"extra:{n}", path, "file" if path.is_file() else "tree")
            for n, path in enumerate(self.extras, 1)
        ]
        parts += [part(f"git:{path.name}", path, "git") for path in self.gits]
        document = {"v": 1, "platform": "x", "pc_id": "p", "parts": parts, "reenter": []}
        return read_sources(json.dumps(document))


def new_repo(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    git(folder, "init", "-q", "-b", "main")
    return folder


def commit(folder: Path, message: str, **files: str) -> str:
    for name, data in files.items():
        put(folder / name, data)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", message)
    return git(folder, "rev-parse", "HEAD")


def two_pcs(base: Path) -> tuple[Pc, Pc]:
    """The new PC has a clone of the old one's Signal at the first commit."""
    old, new = Pc(base / "old"), Pc(base / "new")
    new_repo(old.root)
    commit(old.root, "base", **{".gitignore": GITIGNORE, "README.md": "signal\n"})
    new.parent.mkdir(parents=True)
    git(new.parent, "clone", "-q", str(old.root), str(new.root))
    return old, new


def send(old: Pc, new: Pc, migration: str = MIGRATION) -> tuple[Listing, Staging]:
    """Collect on the old PC and stage on the new one, as the link would."""
    listing = collect(old.paths, old.sources(), None, migration)
    arrived = decode(Listing, json.loads(json.dumps(encode(listing))))
    staging = Staging(new.paths, migration)
    staging.save_listing(arrived)
    wanted = set(staging.missing(arrived))
    for entry in arrived.entries:
        if entry.key in wanted:
            path = source_path(old.paths, listing, entry)
            body = b"".join(framed(entry.key, path, entry.size, entry.mtime_ns))
            assert staging.store(entry, io.BytesIO(body[32:]))
    for n in range(len(arrived.repos)):
        path = bundle_path(old.paths, migration, n)
        size = path.stat().st_size
        body = b"".join(framed("00" * 32, path, size))
        assert staging.store_bundle(n, io.BytesIO(body[32:]), size)
    return arrived, staging


def plan(new: Pc, listing: Listing, staging: Staging):
    return prepare(staging, listing, roots_of(new.paths, new.sources(), None), new.paths)


def move(old: Pc, new: Pc, migration: str = MIGRATION):
    """A whole move; returns (prepared, checklist notes)."""
    listing, staging = send(old, new, migration)
    prepared = plan(new, listing, staging)
    assert not prepared.problems, prepared.problems
    return prepared, place_all(staging, new.paths)


@pytest.fixture
def pcs(tmp_path, monkeypatch) -> tuple[Pc, Pc]:
    """Old and new PC, with git cut off from the user's own configuration."""
    config = put(tmp_path / "gitconfig", "[user]\n\tname = t\n\temail = t@localhost\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setattr(targets, "SPARE_BYTES", 0)
    return two_pcs(tmp_path)

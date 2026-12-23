"""Randomized: random trees on both PCs and a crash at any file operation, then a rerun.

Every sent file is live, in from-old-pc/ or named; every earlier live byte is live or replaced/.
No git here: the repositories have their own tests.
"""

import hashlib
import io
import random
from pathlib import Path

from signal_fleet.move import Entry, Listing, Roots
from signal_fleet.paths import FleetPaths
from signal_fleet.payload import Staging
from signal_fleet.place import files, place_files, prepare, targets

SEEDS = 200
NAMES = ["a", "b", "c", "d/a", "d/b", "e/f/g", "x.db", "x.db-wal", ".env", "tools/t/config.toml"]
OPERATIONS = ("relocate", "make_folder", "keep_aside")


class Crash(BaseException):
    pass


def bytes_below(folder: Path) -> list[bytes]:
    if not folder.exists():
        return []
    return [path.read_bytes() for path in folder.rglob("*") if path.is_file()]


def content(rng: random.Random, name: str) -> bytes:
    data = f"K{rng.randrange(4)}=v\n".encode()
    return b"SQLite format 3\0" + data if name == "x.db" else data


def world(rng: random.Random, base: Path):
    """A new PC with some files, and staging holding some files of an old PC."""
    root = base / "new" / "Signal"
    paths = FleetPaths(root, base / "home")
    (root / ".git").mkdir(parents=True)
    paths.home.mkdir()
    for name in rng.sample(NAMES, rng.randrange(len(NAMES))):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content(rng, name))
    if rng.random() < 0.2 and not (root / "d").exists():
        (root / "d").write_bytes(b"a file where a folder goes\n")
    staging = Staging(paths, "m1")
    sent, entries = {}, []
    for name in sorted(rng.sample(NAMES, rng.randrange(1, len(NAMES)))):
        data = content(rng, name)
        entry = Entry("signal", name, len(data), rng.randrange(1, 10**9), False)
        entries.append(entry)
        sent[name] = data
    old = Roots("linux", "/old/Signal", "/old/home", {"signal": "/old/Signal"})
    listing = Listing(tuple(entries), (), old, ())
    staging.save_listing(listing)
    for entry in entries:
        data = sent[entry.rel]
        assert staging.store(entry, io.BytesIO(data + hashlib.sha256(data).digest()))
    new = Roots("linux", str(root), str(paths.home), {"signal": str(root)})
    return paths, staging, prepare(staging, listing, new, paths), sent


def crash_after(monkeypatch, operations: int) -> None:
    """The n-th file operation is cut off, before or after it happened."""
    count = [0]

    def wrap(real, after):
        def call(*args):
            count[0] += 1
            if count[0] != operations:
                return real(*args)
            if after:
                real(*args)
            raise Crash

        return call

    for name in OPERATIONS:
        monkeypatch.setattr(files, name, wrap(getattr(files, name), operations % 2 == 0))


def test_every_byte_is_somewhere(tmp_path, monkeypatch):
    monkeypatch.setattr(targets, "SPARE_BYTES", 0)
    crashes = 0
    for seed in range(SEEDS):
        rng = random.Random(seed)
        paths, staging, prepared, sent = world(rng, tmp_path / str(seed))
        root = paths.repo_root
        before = [
            p.read_bytes()
            for p in root.rglob("*")
            if p.is_file() and "tools/fleet" not in p.as_posix()
        ]
        with monkeypatch.context() as patch:
            crash_after(patch, rng.randrange(1, 25))
            try:
                named = place_files(staging, prepared, paths)
            except Crash:
                crashes += 1
                named = None
        if named is None:
            named = place_files(staging, prepared, paths)

        replaced = bytes_below(paths.replaced("m1"))
        live = [
            p.read_bytes()
            for p in root.rglob("*")
            if p.is_file() and ".state" not in p.relative_to(root).parts[:3]
        ]
        for data in before:
            assert data in live or data in replaced, f"seed {seed}: a byte of the new PC is lost"
        for name, data in sent.items():
            step = next((s for s in prepared.steps if s.rel == name and s.part == "signal"), None)
            if name == ".env":
                continue  # merged, not copied
            there = step and Path(step.target).is_file() and Path(step.target).read_bytes() == data
            told = any(name in words for words in named) or any(
                name in note.words for note in prepared.named
            )
            assert there or told, f"seed {seed}: {name} is neither there nor named"
    assert crashes > SEEDS // 3

"""Randomized `--in-place` rules (200 seeds): random live and backed-up trees, a file appearing
meanwhile, a crash at any write, one clean rerun.
"""

import contextlib
import os
import random
from dataclasses import dataclass
from pathlib import Path

from support.pc import tree, write

from signal_backup.parts import Part
from signal_backup.restore import inplace

SEEDS = 200
# Short names: 200 seeds of real files take a while on Windows.
RUNTIME = ("tools/c/.state/daemon.json", "tools/c/.state/write-token")
ORDINARY = ("a.md", "tools/c/.state/log", "tools/rooms/.state/rooms.json", "one.db")
IDENTITY = "tools/rooms/.state/identity.json"
ROOMS = ("tools/rooms/.state/rooms.json", IDENTITY)
FOLDER_FILE = "club/minutes.txt"


class Crash(BaseException):
    pass


@dataclass
class World:
    out: Path
    live: Path
    rooms: Path

    @property
    def parts(self) -> dict[str, Part]:
        return {
            "signal": Part("signal", "tree", self.live, True),
            "rooms-folders": Part("rooms-folders", "tree", self.rooms, True),
        }

    def put_back(self):
        folders = {part_id: part_id for part_id in self.parts}
        return inplace.put_back(self.out, self.parts, folders, set())

    def everything(self) -> dict[str, bytes]:
        found = tree(self.live) | {f"rooms/{k}": v for k, v in tree(self.rooms).items()}
        return {k: v for k, v in found.items() if not k.endswith(("restore-hold.json", ".lock"))}


def _make(folder: Path, rng: random.Random) -> World:
    world = World(folder / "out", folder / "live", folder / "rooms")
    for rel in (*ORDINARY, *RUNTIME, IDENTITY):
        if rng.random() < 0.7:
            write(world.out / "signal" / rel, f"backed up {rel}")
    if rng.random() < 0.7:
        write(world.out / "rooms-folders" / FOLDER_FILE, "backed up minutes")
    world.live.mkdir(parents=True)
    for rel in (*ORDINARY, IDENTITY, "new.md", "one.db-wal"):
        if rng.random() < 0.3:
            write(world.live / rel, f"live {rel}")
    return world


def _target(world: World, part: str, rel: str) -> Path:
    return (world.live if part == "signal" else world.rooms) / rel


def _expected(world: World) -> list[str]:
    """What a restore has to leave in place, going by what is there now. No rooms data."""
    present = []
    for rel in tree(world.out / "signal"):
        blocked = rel.endswith(".db") and _target(world, "signal", f"{rel}-wal").exists()
        if rel not in RUNTIME and rel not in ROOMS and not blocked:
            present.append(f"signal:{rel}")
    return present


def _run_seed(folder: Path, seed: int, monkeypatch) -> None:
    rng = random.Random(seed)
    world = _make(folder, rng)
    real_add = inplace.add_file
    crash_at, appear_at, is_after = rng.randrange(10), rng.randrange(10), rng.random() < 0.5
    kept: dict[Path, bytes] = {
        path: path.read_bytes() for path in world.live.rglob("*") if path.is_file()
    }
    calls = []

    def add(source, target):
        number = len(calls)
        calls.append(target)
        if number == appear_at and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"appeared meanwhile")
            kept[target] = b"appeared meanwhile"
        if number == crash_at and not is_after:
            raise Crash
        added = real_add(source, target)
        if number == crash_at:
            raise Crash
        return added

    monkeypatch.setattr(inplace, "add_file", add)
    with contextlib.suppress(Crash):
        world.put_back()
    _check(world, kept)
    monkeypatch.setattr(inplace, "add_file", real_add)
    world.put_back()
    _check(world, kept)

    for entry in _expected(world):
        part, rel = entry.split(":", 1)
        assert _target(world, part, rel).is_file(), f"missing {entry}"


def _check(world: World, kept: dict[Path, bytes]) -> None:
    for path, content in kept.items():
        assert path.read_bytes() == content, f"{path} was changed"
    everything = world.everything()
    assert not [rel for rel in RUNTIME if rel in everything]
    for path in (*(world.live / rel for rel in ROOMS), world.rooms / FOLDER_FILE):
        assert path in kept or not path.exists(), f"{path}: rooms data was put back"


def test_restore_rules(tmp_path, monkeypatch):
    # Flushing made-up files would take most of the time and prove nothing.
    monkeypatch.setattr(os, "fsync", lambda descriptor: None)
    for seed in range(SEEDS):
        try:
            _run_seed(tmp_path / str(seed), seed, monkeypatch)
        except BaseException:
            print(f"failing seed: {seed}")
            raise

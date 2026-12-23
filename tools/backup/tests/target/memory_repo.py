"""An in-memory restic repo for the mirror's randomized tests.

A pack holds blobs, an index names packs, a snapshot names the blobs it needs, so "can this
snapshot still be restored" is computed from a set of files alone.
"""

import hashlib
import io
import random
from functools import cache
from types import SimpleNamespace

from signal_backup.engine import RepoFile

CONFIG = ("config", "config")


@cache
def words(data: bytes) -> tuple[str, ...]:
    return tuple(data.decode().split()[:-1])


@cache
def intact(key, data) -> bool:
    return key == CONFIG or hashlib.sha256(data).hexdigest() == key[1]


class MemPath:
    """Stands in for a repo file or a download folder: real files made the runs too slow."""

    def __init__(self, files: dict, path: str = "nowhere-on-disk") -> None:
        self.files = files
        self.path = path

    def __truediv__(self, name: str):
        return MemPath(self.files, f"{self.path}/{name}")

    def __fspath__(self) -> str:
        return self.path  # never made, so read_back's rmtree has nothing to do

    def mkdir(self, **options) -> None:
        pass

    def write_bytes(self, data: bytes) -> None:
        self.files[self.path] = data

    def read_bytes(self) -> bytes:
        return self.files[self.path]

    def open(self, mode: str):
        return io.BytesIO(self.files[self.path])

    def stat(self):
        return SimpleNamespace(st_size=len(self.files[self.path]))

    def unlink(self) -> None:
        del self.files[self.path]


class Repo:
    """The local repo: `files` as restic would hold them, plus what each one means."""

    def __init__(self, rng: random.Random, label: str) -> None:
        self.rng = rng
        self.config = f"config {label}".encode()  # undamaged
        self.files = {CONFIG: self.config}
        self.packs: dict[str, list[str]] = {}
        self.snapshots: dict[str, tuple[int, list[str]]] = {}
        self.seq = 0
        self._put("keys", [label])

    def scan(self):
        return {
            k: RepoFile(*k, len(v), MemPath({"file": v}, "file")) for k, v in self.files.items()
        }

    def _put(self, kind: str, words: list[str]) -> str:
        data = " ".join([*words, str(self.rng.random())]).encode()
        name = hashlib.sha256(data).hexdigest()
        self.files[kind, name] = data
        return name

    def _pack(self, blobs: list[str]) -> str:
        name = self._put("data", blobs)
        self.packs[name] = blobs
        return name

    def add_snapshot(self) -> None:
        self.seq += 1
        new = [f"b{self.rng.getrandbits(48)}" for _ in range(2)]
        held = sorted({blob for _, blobs in self.snapshots.values() for blob in blobs})
        blobs = new + self.rng.sample(held, min(1, len(held)))
        self._put("index", [self._pack(new)])
        self.snapshots[self._put("snapshots", blobs)] = (self.seq, blobs)

    def retention(self, forgotten: set[str]) -> None:
        """Forget some snapshots, never the newest, then prune and repack."""
        by_age = sorted(self.snapshots, key=lambda n: self.snapshots[n][0])[:-1]
        dropped = [name for name in by_age if self.rng.random() < 0.5]
        forgotten.update(dropped)
        for name in dropped:
            del self.snapshots[name]
            self.files.pop(("snapshots", name), None)
        needed = {blob for _, blobs in self.snapshots.values() for blob in blobs}
        for name, blobs in list(self.packs.items()):
            used = [blob for blob in blobs if blob in needed]
            if used != blobs:
                del self.packs[name]
                del self.files["data", name]
                if used:
                    self._pack(used)
        for key in [k for k in self.files if k[0] == "index"]:
            del self.files[key]
        self._put("index", list(self.packs))


def restorable(files: dict) -> set[str]:
    """The snapshots that could be restored from these files; damaged ones don't count."""
    good = {k: words(v) for k, v in files.items() if k != CONFIG and intact(k, v)}
    indexed = {pack for (kind, _), w in good.items() if kind == "index" for pack in w}
    blobs = {blob for pack in indexed for blob in good.get(("data", pack), [])}
    return {n for (kind, n), w in good.items() if kind == "snapshots" and blobs.issuperset(w)}

"""A stand-in for `Restic` that keeps snapshots in memory and writes a made-up repo to disk.

The repo has the real layout (files named by the SHA-256 of their contents), so the real
mirror, read-back and folder target work on it. Each snapshot needs one data, index and
snapshot file.
"""

import hashlib
import json
import os
from dataclasses import dataclass, field, replace
from pathlib import Path

from signal_backup.engine import BackupResult, Entry, Snapshot, repo_path, snapshot_path
from signal_backup.errors import BackupError, LocalDamage
from signal_backup.parts import Excludes


@dataclass
class _Held:
    snapshot: Snapshot
    files: dict[str, bytes]
    stored: list[tuple[str, str]] = field(default_factory=list)


class FakeRestic:
    """Set `missing`, `added_bytes`, or `fail` (a method name) to steer the next calls."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self.held: list[_Held] = []
        self.missing: tuple[str, ...] = ()
        self.added_bytes = 100
        self.fail = ""
        self.backups = 0
        self.keep = 7

    def _enter(self, name: str) -> None:
        if self.fail == name:
            error = LocalDamage if name == "check" else BackupError
            raise error(f"restic {name} failed: made up")

    def _write(self, kind: str, content: bytes) -> str:
        name = hashlib.sha256(content).hexdigest()
        path = repo_path(self.repo, kind, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return name

    def init(self) -> None:
        self.repo.mkdir(parents=True, exist_ok=True)
        (self.repo / "config").write_bytes(f"config of {self.repo}".encode())
        self._write("keys", b"the key file " + str(self.repo).encode())

    def unlock(self) -> None:
        self._enter("unlock")

    def check(self) -> None:
        self._enter("check")

    def backup(self, roots: list[Path], exclude_file: Path, pc_id: str, seq: int) -> BackupResult:
        self._enter("backup")
        self.backups += 1
        excludes = Excludes.from_file(exclude_file)
        files = {}
        for root in roots:
            found = [root] if root.is_file() else sorted(root.rglob("*"))
            for path in found:
                inside = [path, *path.parents][: len(path.parts) - len(root.parts)]
                if path.is_file() and not any(excludes.matches(p) for p in inside):
                    files[snapshot_path(path)] = path.read_bytes()
        stored = [
            (kind, self._write(kind, f"{kind} of snapshot {seq} {self.backups}".encode()))
            for kind in ("data", "index", "snapshots")
        ]
        snapshot = Snapshot(
            stored[-1][1],
            seq,
            f"2026-12-{self.backups:02d}T03:00:00",
            ("partial", f"seq-{seq}"),
            tuple(str(root) for root in roots),
        )
        self.held.append(_Held(snapshot, files, stored))
        return BackupResult(snapshot.id, self.added_bytes, self.missing)

    def mark_nightly(self, seq: int) -> None:
        held = next(h for h in self.held if h.snapshot.seq == seq)
        repo_path(self.repo, "snapshots", held.snapshot.id).unlink()
        new = self._write("snapshots", f"complete snapshot {seq} {self.backups}".encode())
        held.stored[-1] = ("snapshots", new)
        held.snapshot = replace(held.snapshot, id=new, tags=("nightly", f"seq-{seq}"))

    def snapshots(self) -> list[Snapshot]:
        self._enter("snapshots")
        return sorted((h.snapshot for h in self.held), key=lambda s: s.seq)

    def removable(self, tag: str) -> list[str]:
        self._enter("removable")
        return [s.id for s in self.snapshots() if tag in s.tags][: -self.keep]

    def forget(self, ids: list[str]) -> None:
        for held in [h for h in self.held if h.snapshot.id in ids]:
            repo_path(self.repo, "snapshots", held.snapshot.id).unlink()
            self.held.remove(held)

    def prune(self) -> None:
        self._enter("prune")
        needed = {item for held in self.held for item in held.stored}
        for kind in ("data", "index"):
            for path in (self.repo / kind).rglob("*"):
                if path.is_file() and (kind, path.name) not in needed:
                    path.unlink()

    def _files(self, snapshot: str) -> dict[str, bytes]:
        return next(h for h in self.held if h.snapshot.id == snapshot).files

    def ls(self, snapshot: str, path: str | None = None):
        files = self._files(snapshot)
        folders = {
            file.rsplit("/", depth)[0] for file in files for depth in range(1, file.count("/"))
        }
        yield from (Entry(folder, "dir", 0) for folder in sorted(folders))
        yield from (Entry(file, "file", len(data)) for file, data in files.items())

    def dump(self, snapshot: str, path: str) -> bytes:
        try:
            return self._files(snapshot)[path]
        except KeyError:
            raise BackupError(f"{path}: not found") from None

    def restore(self, snapshot: str, path: str, out: Path, excludes: list[str]) -> None:
        found = False
        for file, data in self._files(snapshot).items():
            if not file.startswith(path + "/"):
                continue
            rel = file[len(path) :]
            found = True
            if any(rel == e or rel.startswith(e + "/") for e in excludes):
                continue
            target = Path(f"{out}{os.sep}{rel.lstrip('/')}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        if not found:
            raise BackupError(f"path {path}: not found")

    def restore_size(self, snapshot: str) -> int:
        return sum(len(data) for data in self._files(snapshot).values())

    def manifest(self, snapshot: str) -> dict:
        return json.loads(
            next(d for p, d in self._files(snapshot).items() if p.endswith("staging/manifest.json"))
        )

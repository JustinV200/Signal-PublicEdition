"""The local restic repo: every restic command the backup uses."""

import json
import tempfile
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from signal_backup.engine.backup_run import BackupResult, Request, make_snapshot
from signal_backup.engine.restic_run import ResticRunner, failure_words, json_lines
from signal_backup.errors import BackupError, LocalDamage

# Days, weeks and months of snapshots kept (spec 7.20).
RETENTION = ("--keep-daily", "7", "--keep-weekly", "4", "--keep-monthly", "3")
_EXIT_FOUND_DAMAGE = 1
_SHORT_S = 600.0
_HOUR_S = 3600.0
_CHECK_S = 2 * _HOUR_S
_PRUNE_S = 4 * _HOUR_S
_RESTORE_S = 22 * _HOUR_S


@dataclass(frozen=True)
class Snapshot:
    """One snapshot. `seq` is our own number: "newest" means the highest, never the latest date."""

    id: str
    seq: int
    time: str
    tags: tuple[str, ...]
    paths: tuple[str, ...]


@dataclass(frozen=True)
class Entry:
    """One thing in a snapshot; `path` is as snapshot_path writes it."""

    path: str
    type: str
    size: int


def _seq(tags: list[str]) -> int:
    numbers = [int(tag[4:]) for tag in tags if tag.startswith("seq-") and tag[4:].isdigit()]
    return max(numbers, default=0)


class Restic:
    """A restic binary, repo and key file. Every method raises BackupError: WrongKey for a key
    that doesn't open the repo, NotFinished for a lock or a time limit.
    """

    def __init__(
        self,
        binary: Path,
        repo: Path,
        key_file: Path,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._runner = ResticRunner(binary, repo, key_file)
        self._sleep = sleep

    def init(self) -> None:
        """Make the repo, only if there's none."""
        if not (self._runner.repo / "config").exists():
            self._runner.run(["init"], _SHORT_S)

    def backup(self, roots: list[Path], exclude_file: Path, pc_id: str, seq: int) -> BackupResult:
        """A new snapshot tagged `partial`; see BackupResult.missing for what it lacks."""
        return make_snapshot(
            self._runner,
            Request(roots, exclude_file, pc_id, seq),
            sleep=self._sleep,
            listing=lambda snapshot: ((e.type, e.path) for e in self.ls(snapshot)),
        )

    def mark_nightly(self, seq: int) -> None:
        """Retag snapshot `seq` as complete. restic gives it a new id."""
        args = ["tag", "--tag", f"seq-{seq}", "--remove", "partial", "--add", "nightly"]
        self._runner.run(args, _SHORT_S)

    def check(self) -> None:
        """Check the repo's structure.

        Raises:
            LocalDamage: restic found a problem (its exit code 1).
            NotFinished: It never got to the end: locked, or out of time.
        """
        done = self._runner.run(["check"], _CHECK_S, ok=(0, _EXIT_FOUND_DAMAGE))
        if done.code == _EXIT_FOUND_DAMAGE:
            raise LocalDamage(f"the local backup failed its check: {failure_words(done)}")

    def snapshots(self) -> list[Snapshot]:
        """All snapshots, lowest seq first."""
        done = self._runner.run(["snapshots"], _SHORT_S)
        found = [
            Snapshot(
                item["id"],
                _seq(item.get("tags") or []),
                item["time"],
                tuple(item.get("tags") or []),
                tuple(item["paths"]),
            )
            for item in _last_json(done.out)
        ]
        return sorted(found, key=lambda s: (s.seq, s.time))

    def removable(self, tag: str) -> list[str]:
        """Ids of the `tag` snapshots retention would drop. Nothing is removed."""
        args = ["forget", "--tag", tag, "--dry-run", "--group-by", "host", *RETENTION]
        done = self._runner.run(args, _HOUR_S)
        return [item["id"] for group in _last_json(done.out) for item in group.get("remove") or []]

    def forget(self, ids: list[str]) -> None:
        """Remove these snapshots; nothing for an empty list."""
        if ids:
            self._runner.run(["forget", *ids], _HOUR_S)

    def prune(self) -> None:
        """Delete data no snapshot needs."""
        self._runner.run(["prune", "--pack-size", "64"], _PRUNE_S)

    def ls(self, snapshot: str, path: str | None = None) -> Iterator[Entry]:
        """Everything in a snapshot, or below `path`."""
        args = ["ls", snapshot] if path is None else ["ls", "--recursive", snapshot, path]
        done = self._runner.run(args, _HOUR_S)
        for item in json_lines(done.out):
            if item.get("message_type") == "node":
                yield Entry(item["path"], item["type"], item.get("size", 0))

    def dump(self, snapshot: str, path: str) -> bytes:
        """One file's bytes."""
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "file"
            self._runner.run(["dump", "--target", str(target), snapshot, path], _SHORT_S)
            return target.read_bytes()

    def restore(self, snapshot: str, path: str, out: Path, excludes: list[str]) -> None:
        """Put the contents of the snapshot's folder `path` into `out`."""
        args = ["restore", f"{snapshot}:{path}", "--target", str(out)]
        for pattern in excludes:
            args += ["--exclude", pattern]
        self._runner.run(args, _RESTORE_S)

    def restore_size(self, snapshot: str) -> int:
        """Bytes a full restore of the snapshot writes."""
        done = self._runner.run(["stats", "--mode", "restore-size", snapshot], _HOUR_S)
        return int(_last_json(done.out)["total_size"])

    def unlock(self) -> None:
        """Remove stale locks a killed restic left."""
        self._runner.run(["unlock"], _SHORT_S)


def _last_json(text: str):
    """The answer of a command that prints one JSON value on its last line."""
    lines = text.strip().splitlines()
    try:
        return json.loads(lines[-1])
    except (IndexError, ValueError) as error:
        raise BackupError("restic's answer looks different than expected") from error

"""The Proton Drive target, over its official CLI."""

# The class has a method named `list`, which would shadow the builtin in annotations.
from __future__ import annotations

import logging
import tempfile
from itertools import batched
from pathlib import Path

from signal_backup.engine import KINDS, RepoFile
from signal_backup.errors import TargetError
from signal_backup.target.base import (
    PC_NAME_FILE,
    TOP_FOLDER,
    RemoteFile,
    is_repo_name,
    text_files,
)
from signal_backup.target.proton_cli import (
    ODD_LISTING,
    entry_name,
    file_entry,
    parse_listing,
    run_cli,
    transfer_timeout_s,
)

_log = logging.getLogger(__name__)
# Keeps a command line under Windows' 32,767 characters.
_PATHS_PER_CALL = 50
# The CLI reads through the whole trash once for each name.
_DELETE_TIMEOUT_S = 1800


def _deletable(trash: list[dict], parents: set[str]) -> list[str]:
    """The names in the trash that only this PC's files have.

    Raises:
        TargetError: A file of the backup's kind doesn't say where it was.
    """
    ours: set[str] = set()
    others: set[str] = set()
    for entry in trash:
        name = entry_name(entry)
        if name is None:
            continue
        is_backup_file = entry.get("type") != "folder" and is_repo_name("data", name)
        if is_backup_file and not isinstance(entry.get("parentUid"), str):
            # Passing it by would let the trash grow without a word.
            raise TargetError(ODD_LISTING)
        (ours if is_backup_file and entry["parentUid"] in parents else others).add(name)
    return sorted(ours - others)


def _size_or_one(entry: dict) -> int:
    """A trashed file's size; 1 if it can't be read, so that it still counts."""
    try:
        return max(file_entry(entry)[1], 1)
    except TargetError:
        return 1


class ProtonTarget:
    """See `Target`. Uploads never overwrite (`-f skip`); a wrong file is removed first."""

    label = "Proton Drive"
    overwrites = False

    def __init__(self, program: Path, path: str, pc_id: str) -> None:
        self._program = program
        self._root = "/" + path.strip("/")
        self._pc = f"{self._root}/{TOP_FOLDER}/{pc_id}"
        # Sizes from the last listings, to time downloads by.
        self._sizes: dict[tuple[str, str], int] = {}

    def _folder(self, kind: str) -> str:
        return self._pc if kind == "config" else f"{self._pc}/{kind}"

    def _entries(self, folder: str, *options: str) -> list[dict]:
        out = run_cli(self._program, ["list", folder, *options, "--json"])
        return parse_listing(out)

    def _names(self, folder: str, *options: str) -> set[str]:
        """The readable names in a folder; other people's odd files don't matter here."""
        return {entry_name(entry) for entry in self._entries(folder, *options)} - {None}

    def _make_folders(self) -> None:
        first, *rest = self._pc.strip("/").split("/")
        current = "/" + first
        for name in rest:
            if name not in self._names(current):
                run_cli(self._program, ["create-folder", current, name])
            current = f"{current}/{name}"
        there = self._names(current)
        for kind in KINDS[1:]:
            if kind not in there:
                run_cli(self._program, ["create-folder", current, kind])

    def prepare(self, host: str) -> None:
        """See `Target.prepare`. A text file that differs from today's is replaced."""
        self._make_folders()
        texts = text_files(host)
        there = self._names(self._pc, "--type", "file")
        stale = [n for n in texts if n in there and self._read(self._pc, n) != texts[n]]
        if stale:
            # Only to the trash: a `delete` there by name could hit a file of the owner's.
            run_cli(self._program, ["trash", *(f"{self._pc}/{n}" for n in stale)])
        with tempfile.TemporaryDirectory() as temp:
            files = []
            for name, text in texts.items():
                path = Path(temp) / name
                path.write_text(text, encoding="utf-8")
                files.append(path)
            self._send(files, self._pc)
        missing = {path.name for path in files} - self._names(self._pc, "--type", "file")
        if missing:
            raise TargetError(f"Proton Drive didn't take {', '.join(sorted(missing))}")

    def list(self, kind: str) -> dict[str, RemoteFile]:
        """See `Target.list`."""
        options = ("--type", "file") if kind == "config" else ()
        found = {}
        for entry in self._entries(self._folder(kind), *options):
            name, size = file_entry(entry)
            if is_repo_name(kind, name):
                found[name] = RemoteFile(name, size)
                self._sizes[kind, name] = size
        return found

    def _send(self, paths: list[Path], folder: str) -> None:
        size = sum(path.stat().st_size for path in paths)
        args = ["upload", *map(str, paths), folder, "-f", "skip", "-t", "--json"]
        run_cli(self._program, args, transfer_timeout_s(size))

    def upload(self, files: list[RepoFile]) -> None:
        """See `Target.upload`."""
        if files:
            self._send([file.path for file in files], self._folder(files[0].kind))

    def download(self, kind: str, names: list[str], into: Path) -> None:
        """See `Target.download`."""
        into.mkdir(parents=True, exist_ok=True)
        for group in batched(names, _PATHS_PER_CALL):
            # `-f skip` would keep a stale file, so it goes first.
            for name in group:
                (into / name).unlink(missing_ok=True)
            remote = [f"{self._folder(kind)}/{name}" for name in group]
            size = sum(self._sizes.get((kind, name), 0) for name in group)
            args = ["download", *remote, str(into), "-f", "skip", "--json"]
            run_cli(self._program, args, transfer_timeout_s(size))
            if not all((into / name).is_file() for name in group):
                raise TargetError("Proton Drive didn't download every file it was asked for")

    def remove(self, kind: str, names: list[str]) -> None:
        """Trash the files; `clear_trash` deletes them."""
        for group in batched(names, _PATHS_PER_CALL):
            run_cli(self._program, ["trash", *(f"{self._folder(kind)}/{n}" for n in group)])

    def clear_trash(self) -> int:
        """See `Target.clear_trash`. Never empties the whole trash.

        `delete` takes a trashed file by its name alone, so a name is only deleted if every
        entry with it was in one of this PC's folders. The names are 64 hex digits, which no
        file of the owner's has; `config` and the text files stay.
        """
        parents = self._kind_uids()
        trash = self._entries("/trash")
        for group in batched(_deletable(trash, parents), _PATHS_PER_CALL):
            try:
                args = ["delete", *(f"/trash/{name}" for name in group)]
                run_cli(self._program, args, _DELETE_TIMEOUT_S)
            except TargetError as error:
                _log.warning("removed files stay in Proton's trash: %s", error)
        left = (e for e in self._entries("/trash") if e.get("parentUid") in parents)
        return sum(_size_or_one(entry) for entry in left)

    def _kind_uids(self) -> set[str]:
        """The ids of this PC's folders, which its trashed files still name."""
        found = {
            entry_name(entry): entry.get("uid")
            for entry in self._entries(self._pc, "--type", "folder")
        }
        uids = [found.get(kind) for kind in KINDS[1:]]
        if not all(isinstance(uid, str) and uid for uid in uids):
            raise TargetError(ODD_LISTING)
        return set(uids)

    def pcs(self) -> dict[str, str]:
        """See `Target.pcs`."""
        top = f"{self._root}/{TOP_FOLDER}"
        found = {}
        for pc_id in sorted(self._names(top, "--type", "folder")):
            found[pc_id] = ""
            if PC_NAME_FILE not in self._names(f"{top}/{pc_id}", "--type", "file"):
                continue
            found[pc_id] = self._read(f"{top}/{pc_id}", PC_NAME_FILE).strip()
        return found

    def _read(self, folder: str, name: str) -> str:
        """One small text file's contents."""
        with tempfile.TemporaryDirectory() as temp:
            run_cli(self._program, ["download", f"{folder}/{name}", temp, "-f", "skip", "--json"])
            return (Path(temp) / name).read_text(encoding="utf-8", errors="replace")

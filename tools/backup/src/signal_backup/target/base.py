"""What the mirror needs from a place off this PC, and what every such place shares.

A target is flat: `<root>/signal-backup/<pc_id>/{keys,data,index,snapshots}/<name>`, with
`config` and two text files in the PC folder.
"""

# The class has a method named `list`, which would shadow the builtin in annotations.
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from signal_backup.engine import RepoFile
from signal_backup.errors import TargetError

TOP_FOLDER = "signal-backup"
PC_NAME_FILE = "pc.txt"
_HOW_TO_FILE = "HOW-TO-RESTORE.txt"
_REPO_NAME = re.compile(r"[0-9a-f]{64}")

_HOW_TO = """\
This folder is the backup of the PC "{host}", made by Signal's tools/backup.
It is a restic repository (restic 0.20.0 or newer). Everything in it is encrypted: without the
backup key nobody can open it.

The normal way: in a Signal checkout, `backup restore --from target`.

By hand:
1. Copy this whole folder to a disk.
2. In the copy, move each file in `data` into a subfolder of `data` named by the file's first
   two characters.
3. Run `restic -r <the copy> snapshots`. restic asks for the key: type it without spaces or
   dashes, in capitals (`backup key show` prints it in groups of 4).
4. Pick a snapshot tagged `nightly`, the one with the highest `seq-` number (one tagged
   `partial` has files left out). Then run
   `restic -r <the copy> restore <snapshot> --target <an empty folder>`.
   If restic names a damaged file, it still restores the others. On Windows it may also say it
   failed to restore timestamp of a folder such as C\\Users: that is harmless.
5. Your files are in that folder under their old full paths. Two kinds aren't where they were:
   look for tools/backup/.state/staging inside it.
   - staging/db/<part>/ holds copies of the databases a tool may write to; those aren't at
     their old paths. `manifest.json` in `staging` lists each part and
     the folder it came from (part `git:x` is `db/git-x`). Stop the tool that uses a database,
     copy it to the same place below that folder, and delete any `-wal` and `-shm` files of
     the same name there.
   - staging/git/<repo>.bundle holds commits that weren't pushed. Clone the remote named in
     <repo>.json, then in the clone run
     `git fetch <full path to repo.bundle> "refs/*:refs/restored/*"`.
     If there's no remote, or it was a folder on the lost PC, run `git init <new folder>` and
     fetch there.
     Changed and new files are under the repo's old path. A worktree copy (a folder in
     .claude/worktrees) holds only those and its .scratch: check its branch out into a new
     folder, then copy them over it.
"""


@dataclass(frozen=True)
class RemoteFile:
    """One file as the target's listing shows it."""

    name: str
    size: int


class Target(Protocol):
    """A place off this PC that holds a copy of the repo. Every method raises TargetError."""

    label: str
    # Whether `upload` replaces a file already there, in one step.
    overwrites: bool

    def prepare(self, host: str) -> None:
        """Make this PC's folders and text files. The only method that creates folders."""

    def list(self, kind: str) -> dict[str, RemoteFile]:
        """The repo files of one kind, by name. A missing folder is an error, not empty."""

    def upload(self, files: list[RepoFile]) -> None:
        """Send files of one kind. Only a fresh listing says whether they arrived."""

    def download(self, kind: str, names: list[str], into: Path) -> None:
        """Fetch files of one kind to `into/<name>`, replacing what's there."""

    def remove(self, kind: str, names: list[str]) -> None:
        """Take files of one kind out of the backup."""

    def clear_trash(self) -> int:
        """Delete this PC's removed files for good.

        Returns:
            The bytes of them still there.
        """

    def pcs(self) -> dict[str, str]:
        """Every PC backed up here: {pc_id: its name, or "" if unknown}."""


def is_repo_name(kind: str, name: str) -> bool:
    """Whether a listed file is a repo file. Anything else is never counted or removed."""
    return name == "config" if kind == "config" else bool(_REPO_NAME.fullmatch(name))


def text_files(host: str) -> dict[str, str]:
    """The readable files each PC folder gets: {name: contents}."""
    return {PC_NAME_FILE: host + "\n", _HOW_TO_FILE: _HOW_TO.format(host=host)}


def open_target(kind: str, path: str, pc_id: str, program: Path | None) -> Target:
    """The target the settings name.

    Args:
        kind: "folder" or "proton".
        path: The folder, or the path inside Proton Drive such as "/my-files".
        pc_id: Which PC's folder to use.
        program: The Proton CLI; not used for a folder.

    Raises:
        TargetError: An unknown kind, or Proton without its CLI.
    """
    # Imported here because both modules import this one.
    from signal_backup.target.folder import FolderTarget
    from signal_backup.target.proton import ProtonTarget

    if kind == "folder":
        return FolderTarget(Path(path), pc_id)
    if kind != "proton":
        raise TargetError(f"unknown backup target kind: {kind}")
    if program is None:
        raise TargetError("the Proton CLI isn't installed (run `backup engine install`)")
    return ProtonTarget(program, path, pc_id)

"""Where fleet's files are, and the two writes that must be on disk when they return."""

import ctypes
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_fleet.errors import Refused

MOVEFILE_REPLACE_EXISTING = 0x1
MOVEFILE_WRITE_THROUGH = 0x8


@dataclass(frozen=True)
class FleetPaths:
    """Every folder and file fleet uses, from the checkout and the user's home."""

    repo_root: Path
    home: Path

    @property
    def state(self) -> Path:
        """Fleet's own state folder, ignored by git and never carried over."""
        return self.repo_root / "tools" / "fleet" / ".state"

    def staging(self, migration: str) -> Path:
        """Where the new PC keeps what arrived until it's placed."""
        return self.state / "arrived" / migration

    def replaced(self, migration: str) -> Path:
        """Where the new PC's own files go when an arriving one takes their place."""
        return self.state / "replaced" / migration

    @property
    def from_old_pc(self) -> Path:
        """Arrived files that are kept for the owner and never used live."""
        return self.state / "from-old-pc"

    @property
    def old_applications(self) -> Path:
        """The job applications the old PC had, for jobhunt on this one."""
        return self.state / "old-applications.csv"

    @property
    def away(self) -> Path:
        """While this exists, sessions and setup turn nothing on."""
        return self.state / "away.json"

    @property
    def departure(self) -> Path:
        """The old PC's saved phase."""
        return self.state / "departure.json"

    @property
    def arrival(self) -> Path:
        """The new PC's saved phase."""
        return self.state / "arrival.json"

    @property
    def checklist(self) -> Path:
        """What the owner still has to do by hand."""
        return self.state / "checklist.json"

    @property
    def going(self) -> Path:
        """The saved going / not going list."""
        return self.state / "going.json"

    @property
    def lock(self) -> Path:
        """One fleet command at a time."""
        return self.state / "fleet.lock"

    @property
    def log(self) -> Path:
        """Fleet's log."""
        return self.state / "fleet.log"

    @property
    def rooms_state(self) -> Path:
        """rooms' state folder, which holds the identity."""
        return self.repo_root / "tools" / "rooms" / ".state"


def real_paths() -> FleetPaths:
    """The paths of the checkout this file is in.

    Raises:
        Refused: it's a linked worktree, which has none of the live state.
    """
    # <root>/tools/fleet/src/signal_fleet/paths.py
    root = Path(__file__).resolve().parents[4]
    if not (root / ".git").is_dir():
        raise Refused(f"{root} isn't the main checkout of Signal; run fleet from that one")
    return FleetPaths(repo_root=root, home=Path.home())


def save_json(path: Path, value: Any) -> None:
    """Replace `path` with `value` as JSON; it's on disk when this returns.

    Raises:
        OSError: the disk is full or the folder can't be written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.tmp")
    with open(temp, "w", encoding="utf-8", newline="\n") as file:
        json.dump(value, file, separators=(",", ":"))
        file.flush()
        os.fsync(file.fileno())
    move_file(temp, path)


def move_file(source: Path, target: Path) -> None:
    """Rename `source` over `target` on the same drive, durably.

    Raises:
        OSError: the rename failed; `source` is still where it was.
    """
    if os.name == "nt":
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        flags = MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH
        if not kernel32.MoveFileExW(str(source), str(target), flags):
            raise ctypes.WinError(ctypes.get_last_error())
        return
    os.replace(source, target)
    # A rename is on disk only once its folder is.
    for folder in {source.parent, target.parent}:
        descriptor = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

"""The going / not going list the owner reads before the copy. Read only."""

import os
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

from signal_fleet.gitwork import ignored_files
from signal_fleet.paths import FleetPaths
from signal_fleet.payload.recipes import Action, action_for
from signal_fleet.payload.repos import find_repos
from signal_fleet.payload.roots import KeyforgeDirs
from signal_fleet.payload.sources import Sources
from signal_fleet.payload.walk import REBUILT, is_rebuilt, path_key, size_of


@dataclass(frozen=True)
class GoingRow:
    """One line of the list. `status`: "whole", "git" (git work only) or "no"."""

    name: str
    status: str
    bytes: int  # "whole": what goes; "git" and "no": what stays
    words: str


def _inside(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder + os.sep)


class _Sorting:
    """The folders that go, to sort every other entry against."""

    def __init__(self, paths: FleetPaths, sources: Sources) -> None:
        repos = find_repos(paths, sources)
        self.checkouts = [path_key(c) for repo in repos for c in repo.checkouts]
        self.ignored = {
            path_key(c): [path_key(Path(c) / name) for name in ignored_files(Path(c))]
            for repo in repos
            for c in repo.checkouts
            if path_key(c) != path_key(paths.repo_root)
        }
        self.signal = path_key(paths.repo_root)
        self.extras = [
            path_key(part.path)
            for part in sources.parts
            if part.id.startswith("extra:") and part.exists
        ]

    def stays(self, entry: str) -> int:
        """The bytes below `entry` that neither git nor an extra path takes."""
        if any(_inside(entry, extra) for extra in self.extras) or entry == self.signal:
            return 0
        if entry in self.ignored:
            left = [
                name
                for name in self.ignored[entry]
                if not any(_inside(name, extra) for extra in self.extras)
            ]
            return sum(size_of(name) for name in left)
        if entry in self.checkouts:
            return 0
        holds = [k for k in (*self.checkouts, *self.extras) if k.startswith(entry + os.sep)]
        if not holds or os.path.islink(entry) or os.path.isjunction(entry):
            return size_of(entry)
        try:
            names = os.listdir(entry)
        except OSError:
            return 0  # a folder that can't be listed has no size to give
        return sum(self.stays(path_key(os.path.join(entry, name))) for name in names)

    def row(self, path: Path) -> GoingRow:
        key = path_key(path)
        if key == self.signal:
            return GoingRow(path.name, "whole", size_of(path), "Signal's own folder")
        if any(_inside(key, extra) for extra in self.extras):
            return GoingRow(path.name, "whole", size_of(path), "an extra path: all of it goes")
        if path.is_symlink() or path.is_junction():
            return GoingRow(path.name, "no", 0, "a link, not followed")
        if any(_inside(c, key) for c in self.checkouts):
            words = "its git work goes; ignored and other files stay"
            return GoingRow(path.name, "git", self.stays(key), words)
        if any(_inside(extra, key) for extra in self.extras):
            return GoingRow(path.name, "no", self.stays(key), "only its extra paths go")
        return GoingRow(path.name, "no", size_of(path), "not part of Signal")


def size_words(count: int) -> str:
    """A size as the owner reads it."""
    if count >= 1024**3:
        return f"{count / 1024**3:.1f} GB"
    return f"{count / 1024**2:.1f} MB"


def _signal_groups(root: Path) -> Iterator[tuple[str | None, str]]:
    """(group, path) for what stays inside Signal's folder; group None is never listed."""
    for folder, folders, files in os.walk(root):
        rel = Path(folder).relative_to(root).as_posix()
        for name in list(folders):
            path = os.path.join(folder, name)
            below = f"{rel}/{name}".removeprefix("./")
            if below == "tools/fleet/.state":  # this move's own records and bundles
                group = None
            elif below == "tools/backup/.state":
                group = "backup's own store"
            elif name.startswith(".profile") or name == "edge-profile":
                group = "browser profiles"
            elif below == "tools/audiohub/models":
                group = "downloaded models"
            elif name == ".venv" or os.path.isfile(os.path.join(path, "pyvenv.cfg")):
                group = "virtualenvs"
            elif name in REBUILT or is_rebuilt(path) or below == "tools/console/web/dist":
                group = "rebuilt folders and caches"
            else:
                continue
            folders.remove(name)
            yield group, path
        for name in files:
            below = f"{rel}/{name}".removeprefix("./")
            if action_for("signal", below) is Action.SKIP:
                sealed = not below.endswith(("daemon.json", "sidecar.json", ".lock", "/token"))
                group = "sign-ins and keys" if sealed else "this PC's run state"
                yield group, os.path.join(folder, name)


def _inside_signal(root: Path) -> tuple[list[GoingRow], int]:
    """The rows for what stays in Signal's folder, and how many of its bytes don't go."""
    sizes: dict[str | None, int] = {}
    for group, path in _signal_groups(root):
        sizes[group] = sizes.get(group, 0) + size_of(path)
    stays = sum(sizes.values())
    sizes.pop(None, None)
    rows = [
        GoingRow(f"Signal: {group}", "no", size, "stays; made or signed in again")
        for group, size in sorted(sizes.items())
    ]
    return rows, stays


def _other_parts(
    sources: Sources, keyforge: KeyforgeDirs | None, parent: str, sorting: _Sorting
) -> list[GoingRow]:
    words = {
        "claude": ("whole", "Claude's folder"),
        "claude-json": ("whole", "kept aside on the new PC, not used"),
        "rooms-folders": ("whole", "the rooms folders"),
        "vault": ("no", "sealed to this PC; its logins become checklist lines"),
        "signal-keys": ("no", "sealed to this PC"),
    }
    rows = []
    for part in sources.parts:
        outside = not _inside(path_key(part.path), parent)
        if not part.exists:
            continue
        if not part.is_known:
            rows.append(GoingRow(part.id, "no", size_of(part.path), "a part fleet doesn't know"))
        elif part.id in words:
            status, text = words[part.id]
            rows.append(GoingRow(part.id, status, size_of(part.path), text))
        elif part.id.startswith("extra:") and outside:
            rows.append(GoingRow(part.path, "whole", size_of(part.path), "an extra path"))
        elif part.id.startswith("git:") and outside:
            stays = sorting.stays(path_key(part.path))
            rows.append(GoingRow(part.path, "git", stays, "its git work goes; ignored files stay"))
    if keyforge and Path(keyforge.model).is_dir():
        size = size_of(keyforge.model) + size_of(keyforge.users)
        rows.append(GoingRow("KeyForge's model", "whole", size, "the model and your adapters"))
    return rows


def going(
    paths: FleetPaths, sources: Sources, keyforge: KeyforgeDirs | None
) -> tuple[GoingRow, ...]:
    """Every entry of the folder that holds Signal's checkout, then what else goes or stays."""
    parent = paths.repo_root.parent
    sorting = _Sorting(paths, sources)
    rows = [sorting.row(path) for path in sorted(parent.iterdir())]
    rows += _other_parts(sources, keyforge, path_key(parent), sorting)
    inside, stays = _inside_signal(paths.repo_root)
    rows = [
        replace(row, bytes=max(row.bytes - stays, 0))
        if path_key(parent / row.name) == sorting.signal
        else row
        for row in rows
    ]
    return tuple(rows + inside)

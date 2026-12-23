"""Get the selected files out of a snapshot into a new folder: each part, then the staged
database copies in their places, then whatever the rooms rules drop is taken out again.

Unpushed work comes out as `git/<name>.bundle`, `.json` and `git/<name>/worktrees/<n>/`.
"""

import json
import os
import shutil
import stat
from collections.abc import Callable
from pathlib import Path

from signal_backup.engine import Restic
from signal_backup.restore import rooms
from signal_backup.restore.choose import in_snapshot
from signal_backup.restore.place import long_path
from signal_backup.restore.selection import Selection, folder_name, join

_STAGED = ".staging"


def extract(restic: Restic, selection: Selection, out: Path) -> list[str]:
    """Write the selection into `out`, an empty folder of ours.

    Returns:
        What to tell the user.

    Raises:
        BackupError: restic failed.
        OSError: A file couldn't be written.
    """
    notes = []
    for part in selection.trees:
        if not _extract_part(restic, selection, part, out):
            notes.append(f"{part['id']}: nothing to restore from this snapshot")
    _extract_databases(restic, selection, out)
    for part in selection.trees:
        _scrub(
            out / folder_name(part["id"]),
            lambda rel, part=part: selection.is_dropped(part, _part_rel(selection, part, rel)),
        )
    if selection.repos:
        notes += _extract_repos(restic, selection, out)
    return notes


def _part_rel(selection: Selection, part: dict, rel: str) -> str:
    """A path in a part's output folder as a path within the part."""
    return selection.path if part["kind"] == "file" else rel


def _extract_part(restic: Restic, selection: Selection, part: dict, out: Path) -> bool:
    source = join(part["snapshot_path"], selection.path)
    entry = selection.listing.get(source)
    folder = out / folder_name(part["id"])
    if entry is None or selection.is_dropped(part, selection.path):
        return bool(selection.databases(part))
    if entry.type == "dir":
        restic.restore(selection.chosen.snapshot.id, source, folder / selection.path, [])
    else:
        # restic restores folders only, so one file is dumped.
        name = source.rsplit("/", 1)[-1]
        target = folder / (selection.path if part["kind"] == "tree" else name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(restic.dump(selection.chosen.snapshot.id, source))
    return True


def _extract_databases(restic: Restic, selection: Selection, out: Path) -> None:
    wanted = [(part, selection.databases(part)) for part in selection.trees]
    if not any(found for _, found in wanted):
        return
    staged = out / _STAGED
    snapshot = selection.chosen.snapshot.id
    restic.restore(snapshot, f"{selection.chosen.staging}/db", staged, [])
    for part, found in wanted:
        for rel, _ in found:
            target = long_path(out / folder_name(part["id"]) / rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(long_path(staged / folder_name(part["id"]) / rel), target)
    _remove_tree(staged)


def _extract_repos(restic: Restic, selection: Selection, out: Path) -> list[str]:
    snapshot = selection.chosen.snapshot.id
    records = f"{selection.chosen.staging}/git"
    if records not in selection.listing:
        return []
    restic.restore(snapshot, records, out / "git", [])
    names = {part["id"].removeprefix("git:") for part in selection.repos}
    for file in (out / "git").iterdir():
        if file.suffix in (".bundle", ".json") and file.stem not in names:
            _unlink(file)
    notes = []
    for name in sorted(names):
        notes += _extract_worktrees(restic, selection, name, out / "git")
    return notes


def _extract_worktrees(restic: Restic, selection: Selection, name: str, git: Path) -> list[str]:
    record = git / f"{name}.json"
    if not record.is_file():
        return [f"git:{name}: its record isn't in this snapshot"]
    notes = []
    for number, worktree in enumerate(json.loads(record.read_text("utf-8"))["worktrees"]):
        covered = selection.covering_part(worktree["path"])
        folder = in_snapshot(worktree["path"])
        if covered:
            what = " (only its changed files and .scratch)" if number else ""
            notes.append(f"git:{name}: {worktree['path']} is in the part {covered}{what}")
        elif folder in selection.listing:
            target = git / name / "worktrees" / str(number)
            excludes = [f"/{rel}" for rel in selection.inner(folder)]
            restic.restore(selection.chosen.snapshot.id, folder, target, excludes)
            _scrub(
                target,
                lambda rel, folder=folder: rooms.is_dropped(
                    selection.policy, "git", rel, join(folder, rel)
                ),
            )
    return notes


def _scrub(folder: Path, is_dropped: Callable[[str], bool]) -> None:
    """Remove from our own output what mustn't be in it; `is_dropped` gets "/" paths."""
    root = long_path(folder)
    for where, names, files in os.walk(root):
        below = Path(where).relative_to(root)
        for name in list(names):
            if is_dropped((below / name).as_posix()):
                _remove_tree(Path(where, name))
                names.remove(name)
        for name in files:
            if is_dropped((below / name).as_posix()):
                _unlink(Path(where, name))


def _unlink(path: Path) -> None:
    """Windows won't delete a read-only file."""
    try:
        path.unlink()
    except PermissionError:
        path.chmod(stat.S_IWRITE)
        path.unlink()


def _remove_tree(folder: Path) -> None:
    def make_writable(function, path, error) -> None:
        os.chmod(path, stat.S_IRWXU)
        function(path)

    if os.path.isjunction(folder) or folder.is_symlink():
        folder.unlink() if folder.is_symlink() else os.rmdir(folder)
    else:
        shutil.rmtree(long_path(folder), onexc=make_writable)

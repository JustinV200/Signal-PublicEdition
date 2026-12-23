"""Put a reviewed local skill folder into the room folder, for the scanner to post.

Part of skills/. Importing doesn't approve. Every check runs before anything is written, and the
sync record isn't touched: the scanner posts the new versions on its next tick.
"""

import io
import logging
import os
from pathlib import Path
from typing import Any

from signal_rooms.files import (
    FilePathError,
    FileSync,
    check_rel_path,
    is_link_or_reparse,
    path_key,
    safe_room_path,
    scan_folder,
)
from signal_rooms.files.transfer import (
    PlaceRefused,
    copy_verified,
    disk_rel,
    make_parents,
    matches_record,
)
from signal_rooms.skills.model import (
    NAME_PATTERN,
    SKILL_FILE,
    SKILLS_DIR,
    SkillFile,
    SkillRefused,
    SkillSnapshot,
    dot_name,
)
from signal_rooms.skills.service import RoomSkills
from signal_rooms.skills.tree import read_folder

log = logging.getLogger(__name__)
_WAITING = "A local change to this skill is waiting to sync. Try again in a moment."


def _checked_snapshot(folder: str, name: str, digest: str) -> SkillSnapshot:
    """The folder's skill, if it is the reviewed one and every file can be shared."""
    if not NAME_PATTERN.fullmatch(name):
        raise SkillRefused("bad_name", "A skill name is 1 to 64 of a-z, 0-9 and -.")
    snapshot = read_folder(folder)
    if snapshot.digest != digest:
        raise SkillRefused("changed", "The folder changed since you reviewed it. Review it again.")
    if not any(f.path == SKILL_FILE and f.text is not None for f in snapshot.files):
        raise SkillRefused("no_skill_file", f"There is no text {SKILL_FILE} at the top.")
    if hidden := dot_name(f.path for f in snapshot.files):
        words = f"{hidden} has a name that starts with a dot."
        raise SkillRefused("dot_name", f"{words} A skill can't hold hidden files or folders.")
    seen: set[str] = set()
    for file in snapshot.files:
        # A file left out would change the hash, so one that can't be shared refuses the lot.
        try:
            key = path_key(check_rel_path(f"{SKILLS_DIR}/{name}/{file.path}"))
        except FilePathError as error:
            raise SkillRefused("import", f"{file.path} can't be shared: {error}") from error
        if key in seen:
            raise SkillRefused("import", f"{file.path} differs from another file only in case.")
        seen.add(key)
    return snapshot


def _only_going(folder: Path, going: set[Path]) -> bool:
    """True when `folder` holds nothing but subfolders and files that are about to be removed."""
    with os.scandir(folder) as entries:
        for entry in entries:
            if is_link_or_reparse(entry.stat(follow_symlinks=False)):
                return False
            if entry.is_dir(follow_symlinks=False):
                if not _only_going(Path(entry.path), going):
                    return False
            elif Path(entry.path) not in going:
                return False
    return True


def _target(sync: FileSync, file: SkillFile, name: str, going: set[Path]) -> str:
    """Where `file` goes, spelled as on disk; refused if anything of the owner's is in the way.

    `going` are the old files the import removes first, so they are in nobody's way.
    """
    rel = f"{SKILLS_DIR}/{name}/{file.path}"
    disk = disk_rel(sync.folder, rel)
    # Another spelling on disk would sync under that spelling and change the hash.
    if disk.split("/")[2:] != file.path.split("/"):
        raise SkillRefused("import", f"{disk} is already there, spelled differently.")
    parts = disk.split("/")
    if any(sync.folder.joinpath(*parts[:end]) in going for end in range(3, len(parts))):
        return disk  # a file that becomes a folder
    path = safe_room_path(sync.folder, disk)
    if path.is_dir():  # a folder that becomes a file
        if not _only_going(path, going):
            raise SkillRefused("import", f"{disk} is a folder with other things in it.")
    elif not matches_record(path, sync.state.get(path_key(rel))):
        raise SkillRefused("import", _WAITING)
    return disk


def _removals(skills: RoomSkills, sync: FileSync, name: str, keep: set[str]) -> list[Path]:
    """Our synced files of the skill that the new one lacks; refuses unsynced changes."""
    current = skills.found(sync).get(name)
    if current and not all(entry.synced for entry in current.files):
        raise SkillRefused("not_synced", "This skill isn't fully synced yet. Try again shortly.")
    scan = scan_folder(sync.folder)
    if scan is None:
        raise SkillRefused("import", "The room folder is missing.")
    old = []
    for key, local in scan.files.items():
        if not key.startswith(f"{SKILLS_DIR}/{name}/"):
            continue
        path = safe_room_path(sync.folder, local.path)
        if not matches_record(path, sync.state.get(key)):
            raise SkillRefused("import", _WAITING)
        if key not in keep:
            old.append(path)
    return old


def _clear_folder(folder: Path) -> None:
    """Remove a tree of empty folders (`_only_going` has already refused links in it)."""
    for child in folder.iterdir():
        _clear_folder(child)
    folder.rmdir()


def _remove(old: list[Path], top: Path) -> None:
    """Delete the old files, and the folders under `top` that this empties."""
    for path in old:
        path.unlink(missing_ok=True)
    for path in old:
        parent = path.parent
        while parent != top and parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent


def _write(folder: Path, disk: str, file: SkillFile) -> None:
    """Place one file through a verified temp beside it."""
    target = make_parents(folder, disk)
    temp = copy_verified(io.BytesIO(file.data), target.parent, file.sha256, len(file.data))
    try:
        safe_room_path(folder, disk)  # again, right before the replace
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def _place(
    skills: RoomSkills, sync: FileSync, name: str, snapshot: SkillSnapshot, replace: bool
) -> None:
    """Check everything, then remove and write. The caller holds `sync.lock`."""
    top = safe_room_path(sync.folder, disk_rel(sync.folder, f"{SKILLS_DIR}/{name}"))
    if not replace and (name in skills.found(sync) or os.path.lexists(top)):
        raise SkillRefused("taken", f"This room already has a '{name}' skill.")
    keep = {path_key(f"{SKILLS_DIR}/{name}/{f.path}") for f in snapshot.files}
    old = _removals(skills, sync, name, keep) if replace else []
    targets = [(_target(sync, file, name, set(old)), file) for file in snapshot.files]
    # shortcut: a disk error half way leaves part of a skill, shown as unapproved; import again
    # with replace.
    _remove(old, top)  # first, so an old file can't block a new folder of the same name
    for disk, file in targets:
        path = sync.folder.joinpath(*disk.split("/"))
        if path.is_dir():
            _clear_folder(path)
        _write(sync.folder, disk, file)


def import_skill(
    skills: RoomSkills,
    room_id: str,
    folder: str,
    name: str,
    digest: str,
    replace: bool,
) -> dict[str, Any]:
    """Copy the reviewed skill in `folder` to `skills/<name>/` in the room.

    `digest` is what the review showed; `replace` allows overwriting a skill of that name.
    Returns `{name, digest, file_count}`.

    Raises:
        SkillRefused: nothing was written, unless the disk failed half way.
    """
    sync = skills.open_sync(room_id)
    snapshot = _checked_snapshot(folder, name, digest)
    try:
        with sync.lock:
            _place(skills, sync, name, snapshot, replace)
    except (FilePathError, PlaceRefused) as error:
        raise SkillRefused("import", f"Couldn't write the skill: {error}") from error
    except OSError as error:  # its text holds local paths: log it, don't send it
        log.warning("skills: import failed: %s", error)
        raise SkillRefused("import", "Couldn't write the skill. Try again.") from error
    return {"name": name, "digest": snapshot.digest, "file_count": len(snapshot.files)}

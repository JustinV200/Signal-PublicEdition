"""A skill folder read into memory and hashed: what the review shows and Approve installs.

Reading refuses anything that isn't a plain folder or a plain file with one link:
symlinks, Windows junctions and other reparse points, hardlinks (a hardlink in a
pending skill could be the owner's real file, edited behind the review), devices
and pipes. The total size and the file and folder count are capped (limits.py). Each file is
opened, then checked to be the same file that was inspected, so a swap between the
check and the read is refused too.

Approve installs from the bytes held here, never by copying the folder again, so
what lands is exactly what was hashed. Every write is read back, so what is on disk
is what was checked.
"""

import hashlib
import os
import stat
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from signal_console.skills.imports.limits import (
    MAX_FILE_COUNT,
    MAX_TOTAL_BYTES,
    PATH_TOO_LONG,
    ImportRefused,
)
from signal_console.skills.imports.words import file_words, os_error_words

# Windows marks symlinks, junctions and other redirecting entries with this attribute.
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
# O_NOFOLLOW refuses a final-component symlink at open on POSIX (Windows has none:
# the same-file check after open covers it there).
_OPEN_FLAGS = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
# The longest paths Windows takes without long path support, in UTF-16 units.
_MAX_FILE_PATH = 259
_MAX_FOLDER_PATH = 247
_UNMOVABLE = (
    "Your installed copy has a path too long to move aside, so nothing was installed. "
    "Shorten its file names, or delete that skill by hand, then approve again."
)
_CANNOT_STORE = (
    "This PC can't store this skill's files exactly as they are, so nothing was saved. "
    "Two of its names may differ only in case."
)


@dataclass(frozen=True)
class SkillFile:
    """One file: its path inside the skill (with "/"), its bytes and their SHA-256."""

    path: str
    data: bytes

    @cached_property
    def sha256(self) -> str:
        """The hex SHA-256 of the bytes."""
        return hashlib.sha256(self.data).hexdigest()

    @cached_property
    def is_binary(self) -> bool:
        """True for a file the review lists as "binary, not shown" (a NUL byte, or not UTF-8)."""
        return b"\0" in self.data or self.text is None

    @cached_property
    def text(self) -> str | None:
        """The UTF-8 text, or None when the bytes aren't UTF-8."""
        try:
            return self.data.decode("utf-8")
        except UnicodeDecodeError:
            return None


@dataclass(frozen=True)
class Snapshot:
    """A whole skill: its files sorted by path."""

    files: tuple[SkillFile, ...]

    @cached_property
    def digest(self) -> str:
        """The snapshot hash: SHA-256 over every file's path and hash, in path order."""
        joined = "".join(f"{file.path}\0{file.sha256}\n" for file in self.files)
        return hashlib.sha256(joined.encode("utf-8")).hexdigest()

    @property
    def total_bytes(self) -> int:
        """The size of every file added up."""
        return sum(len(file.data) for file in self.files)

    def file(self, path: str) -> SkillFile | None:
        """The file at `path` ("/" separated), or None."""
        return next((file for file in self.files if file.path == path), None)


def read_tree(root: Path, skip: frozenset[str] = frozenset()) -> Snapshot:
    """Read every file under `root` into a Snapshot.

    Args:
        root: The skill folder.
        skip: Names left out at the top level (".git" for a clone).

    Raises:
        ImportRefused: `root` isn't a plain folder, or the tree holds a link, a hardlink
            or a special file, or a name that isn't valid text, or is over the size or
            file-and-folder-count cap.
    """
    try:
        root_info = os.lstat(root)
    except OSError as error:
        raise ImportRefused(f"Can't read the skill folder: {os_error_words(error)}.") from error
    except ValueError as error:  # a NUL, or a path longer than Windows takes at all
        raise ImportRefused("That isn't a usable folder path.") from error
    if _is_link(root_info) or not stat.S_ISDIR(root_info.st_mode):
        raise ImportRefused("The skill must be a plain folder, not a link or a file.")
    files: list[SkillFile] = []
    total_bytes = entry_count = 0
    folders = [(root, "")]
    while folders:
        folder, prefix = folders.pop()
        with os.scandir(folder) as listing:
            entries = sorted(listing, key=lambda item: item.name)
        for entry in entries:
            if not prefix and entry.name in skip:
                continue
            relative = prefix + entry.name
            _refuse_unreadable_name(relative)
            # os.lstat, not entry.stat(): on Windows a DirEntry's stat has no inode or link count.
            info = os.lstat(entry.path)
            _refuse_links(entry, info, relative)
            # Folders count too, so a tree of empty folders can't walk without limit.
            entry_count += 1
            if stat.S_ISDIR(info.st_mode):
                _refuse_over_cap(entry_count, total_bytes)
                folders.append((Path(entry.path), relative + "/"))
                continue
            total_bytes += info.st_size
            _refuse_over_cap(entry_count, total_bytes)
            files.append(SkillFile(relative, _read_file(Path(entry.path), info, relative)))
    return Snapshot(tuple(sorted(files, key=lambda file: file.path)))


def write_tree(snapshot: Snapshot, destination: Path, lands_at: Path) -> None:
    """Write the snapshot's files into `destination`, then read them back.

    The read-back covers every way a file system changes what it was asked to store
    (names differing only in case, trailing dots and spaces, device names, the same path
    twice) and applies read_tree's caps. A refused write leaves what it wrote; the caller
    deletes `destination`.

    Args:
        snapshot: The files to write.
        destination: A folder that must not exist yet.
        lands_at: Where the caller moves `destination` afterwards. Paths must fit there too:
            a folder renamed to a longer name could hold files nothing can open or delete.

    Raises:
        ImportRefused: A path too long for Windows, or files that can't be stored exactly.
        OSError: `destination` exists or can't be written.
    """
    if os.name == "nt":
        for folder in (destination, lands_at):
            _refuse_long_paths(snapshot, folder)
    destination.mkdir(parents=True, exist_ok=False)
    try:
        for file in snapshot.files:
            target = destination.joinpath(*file.path.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as handle:  # "x": never write through something already there
                handle.write(file.data)
    except (FileExistsError, FileNotFoundError, NotADirectoryError) as error:
        raise ImportRefused(_CANNOT_STORE) from error
    if read_tree(destination).digest != snapshot.digest:
        raise ImportRefused(_CANNOT_STORE)


def _refuse_long_paths(snapshot: Snapshot, destination: Path) -> None:
    """Refuse before anything is written: Windows fails a long path with a misleading error."""
    root = os.path.abspath(destination)
    for file in snapshot.files:
        target = os.path.join(root, *file.path.split("/"))
        folder = os.path.dirname(target)  # the deepest folder, so the longest one
        if _utf16_units(target) > _MAX_FILE_PATH or _utf16_units(folder) > _MAX_FOLDER_PATH:
            raise ImportRefused(PATH_TOO_LONG)


def refuse_unmovable(folder: Path, moved_to: Path) -> None:
    """Refuse a folder that would hold paths too long to delete once renamed to `moved_to`.

    Only Windows has the limit. Links aren't followed: deleting doesn't follow them either.

    Raises:
        ImportRefused: A path in `folder` would be too long under `moved_to`.
        OSError: `folder` can't be listed.
    """
    if os.name != "nt":
        return
    folders = [(str(folder), os.path.abspath(moved_to))]
    while folders:
        current, moved = folders.pop()
        with os.scandir(current) as entries:
            for entry in entries:
                path = os.path.join(moved, entry.name)
                is_folder = entry.is_dir(follow_symlinks=False) and not entry.is_junction()
                if _utf16_units(path) > (_MAX_FOLDER_PATH if is_folder else _MAX_FILE_PATH):
                    raise ImportRefused(_UNMOVABLE)
                if is_folder:
                    folders.append((entry.path, path))


def _utf16_units(text: str) -> int:
    """The length Windows counts."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _is_link(info: os.stat_result) -> bool:
    """A symlink, a junction or any other reparse point."""
    attributes = getattr(info, "st_file_attributes", 0)
    return stat.S_ISLNK(info.st_mode) or bool(attributes & _REPARSE_POINT)


def _refuse_links(entry: os.DirEntry[str], info: os.stat_result, relative: str) -> None:
    """Refuse a link or a special file; a plain folder or a plain file passes."""
    if _is_link(info) or entry.is_junction():
        raise ImportRefused(f"Links aren't allowed in a skill: {file_words(relative)} is a link.")
    if stat.S_ISDIR(info.st_mode):
        return
    if not stat.S_ISREG(info.st_mode):
        raise ImportRefused(
            f"Only plain files are allowed in a skill: {file_words(relative)} isn't one."
        )
    if info.st_nlink > 1:
        raise ImportRefused(f"Hardlinks aren't allowed in a skill: {file_words(relative)} is one.")


def _refuse_unreadable_name(relative: str) -> None:
    """Refuse a name that isn't valid text (a lone surrogate): it can't be hashed or sent."""
    try:
        relative.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ImportRefused(
            f"{file_words(relative)} has a name that isn't valid text. Rename it."
        ) from error


def _refuse_over_cap(entry_count: int, total_bytes: int) -> None:
    """Refuse once the file and folder count or the total size passes its cap."""
    if entry_count > MAX_FILE_COUNT:
        raise ImportRefused(f"A skill can hold at most {MAX_FILE_COUNT} files and folders.")
    if total_bytes > MAX_TOTAL_BYTES:
        raise ImportRefused(f"A skill can be at most {MAX_TOTAL_BYTES // (1024 * 1024)} MB.")


def _read_file(path: Path, checked: os.stat_result, relative: str) -> bytes:
    """The file's bytes, refused if what was opened isn't the file that was checked."""
    descriptor = os.open(path, _OPEN_FLAGS)
    with os.fdopen(descriptor, "rb") as handle:
        opened = os.fstat(handle.fileno())
        swapped = (opened.st_dev, opened.st_ino) != (checked.st_dev, checked.st_ino)
        if swapped or opened.st_nlink > 1 or not stat.S_ISREG(opened.st_mode):
            raise ImportRefused(
                f"{file_words(relative)} changed while it was being read. Import it again."
            )
        # One byte over the checked size shows it grew after the check.
        data = handle.read(checked.st_size + 1)
    if len(data) != checked.st_size:
        raise ImportRefused(
            f"{file_words(relative)} changed while it was being read. Import it again."
        )
    return data

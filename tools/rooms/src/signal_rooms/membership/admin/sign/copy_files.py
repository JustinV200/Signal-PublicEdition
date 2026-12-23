"""Deletes the local copy of a room (except its log) and a forgotten room's state folder.

Part of membership/admin/sign; leave.py and admin/forget.py call it. A copy is deleted only from a
real folder that sits
directly in the rooms home and holds this very room's create entry, and never follows a link.
The folder, or one inside it, can be moved and another folder or a link put in its place while a big
copy is being deleted. So each folder is checked when it is entered, and right before every removal
its path must still lead to that same folder. Only a swap in the instant between that look and the
one removal after it would go unnoticed.
"""

import os
import stat
from collections.abc import Callable, Iterable
from functools import partial
from pathlib import Path

from signal_rooms.membership.admin.deps import AdminError

OUTSIDE_HOME_TEXT = "That folder isn't inside your rooms folder, so it won't be deleted."
NOT_THIS_ROOM_TEXT = (
    "This room's files aren't in the folder where Signal keeps them (was it moved?), so nothing "
    "was deleted."
)
STOPPED_TEXT = "The room's folder was moved or replaced while it was being deleted, so it stopped."
LOG_FOLDER = "log"  # compared without case: Windows opens `Log` by this name too
MAX_LEFT_NAMED = 5
STATE_STUCK = "Signal's data for the room"


def _is_link(path: Path) -> bool:
    """A symlink or (on Windows) a junction: never followed, only unlinked."""
    return path.is_symlink() or os.path.isjunction(path)


def check_room_folder(folder: Path, rooms_home: Path, room_id: str) -> None:
    """Refuse a folder that isn't this room's own folder directly inside the rooms home.

    Raises:
        AdminError: it is a link, sits elsewhere, or doesn't hold the room's create entry (the
            copy was moved away, and what is there now may be another room).
    """
    if _is_link(folder) or folder.parent.resolve() != rooms_home.resolve():
        raise AdminError(OUTSIDE_HOME_TEXT)
    log = folder / LOG_FOLDER
    if _is_link(log) or not (log / f"{room_id}.json").is_file():
        raise AdminError(NOT_THIS_ROOM_TEXT)


def name_some(names: list[str]) -> str:
    """The first few names, and how many more there are."""
    more = f" and {len(names) - MAX_LEFT_NAMED} more" if len(names) > MAX_LEFT_NAMED else ""
    return ", ".join(names[:MAX_LEFT_NAMED]) + more


def _guard(folder: Path, check_above: Callable[[], None]) -> Callable[[], None]:
    """Enter `folder`: returns the check to run before each removal directly inside it.

    The check is one look at the path, which follows links, so it notices a swap or a link at any
    level. `lstat` doesn't follow one, so a link entered by mistake never passes.

    Raises:
        AdminError: `check_above` refuses what is around the folder.
        FileNotFoundError: the folder is gone.
    """
    entered = os.lstat(folder)
    check_above()

    def check() -> None:
        try:
            now = os.stat(folder)
        except FileNotFoundError:
            check_above()  # only this folder is gone, and everything in it too
            return
        # An id of 0 means the disk gives none, so nothing can be told apart: refuse.
        if not now.st_ino or (now.st_dev, now.st_ino) != (entered.st_dev, entered.st_ino):
            raise AdminError(NOT_THIS_ROOM_TEXT)

    return check


def _retry_writable(
    remove: Callable[[Path], object], path: Path, check: Callable[[], None], left: list[Path]
) -> None:
    """Clear the read-only bit (Git's objects have it) and try once more; a file that vanished
    meanwhile is done, anything else goes on `left`."""
    try:
        check()  # chmod changes the file at the path too, whichever that is now
        if not _is_link(path):  # chmod would follow the link to its target
            os.chmod(path, os.stat(path).st_mode | stat.S_IWRITE)
        check()
        remove(path)
    except FileNotFoundError:
        pass
    except OSError:
        left.append(path)


def _children(folder: Path) -> list[Path]:
    try:
        return list(folder.iterdir())
    except FileNotFoundError:
        return []


def _remove(path: Path, check: Callable[[], None], left: list[Path]) -> None:
    """Remove one file, link or folder tree; what can't be removed goes on `left`. `check` is the
    guard of the folder `path` is in."""
    is_folder = path.is_dir() and not _is_link(path)
    if is_folder:
        try:
            check_inside = _guard(path, check)
            inside = _children(path)
        except FileNotFoundError:
            return
        except OSError:
            left.append(path)  # it couldn't be opened
            return
        for child in inside:
            _remove(child, check_inside, left)
    # A junction is removed as a folder, a symlink as a file.
    remove = os.rmdir if is_folder or os.path.isjunction(path) else os.unlink
    check()
    try:
        remove(path)
    except FileNotFoundError:
        pass
    except OSError:
        _retry_writable(remove, path, check, left)


def _own_files(folder: Path) -> list[Path]:
    return [child for child in _children(folder) if child.name.casefold() != LOG_FOLDER]


def _log_extras(folder: Path) -> list[Path]:
    """Everything in `log` that isn't a log entry (the items)."""
    inside = _children(folder / LOG_FOLDER)
    return [p for p in inside if p.suffix != ".json" or _is_link(p) or not p.is_file()]


def _names(folder: Path, left: Iterable[Path]) -> list[str]:
    """`left` as names inside the room folder, without a folder that something in it explains."""
    left = list(left)
    return [
        path.relative_to(folder).as_posix()
        for path in left
        if not any(path in other.parents for other in left)
    ]


def delete_copy_files(folder: Path, rooms_home: Path, room_id: str) -> list[str]:
    """Delete everything in the room folder except `log/*.json` (the log stays, so members can
    still pull our leave). Carries on past a file that can't be deleted.

    Returns the files and folders left behind, named from the room folder.

    Raises:
        AdminError: `check_room_folder` refuses the folder. Up front nothing is deleted; later on
            deleting stops there, and the words name what is left.
        OSError: the folder couldn't be listed.
    """
    check_room_folder(folder, rooms_home, room_id)
    check_room = partial(check_room_folder, folder, rooms_home, room_id)
    left: list[Path] = []
    for inside, list_items in ((folder, _own_files), (folder / LOG_FOLDER, _log_extras)):
        todo: list[Path] = []
        try:
            check = _guard(inside, check_room)
            found = list_items(folder)
            check()  # so what was listed, and may be named below, is this room's
            todo = found
            while todo:
                _remove(todo[0], check, left)
                todo.pop(0)
        except (AdminError, FileNotFoundError) as moved:
            names = _names(folder, dict.fromkeys([*left, *todo]))
            still = f" Not deleted: {name_some(names)}." if names else ""
            raise AdminError(STOPPED_TEXT + still) from moved
    return _names(folder, left)


def delete_state_folder(folder: Path) -> list[str]:
    """Delete `folder` (a room's state folder) and all in it, never following a link.

    Returns what is left, named from inside it. Never raises for a file problem.
    """
    left: list[Path] = []
    try:
        _remove(folder, _guard(folder.parent, lambda: None), left)
    except FileNotFoundError:
        return []
    except (AdminError, OSError):  # swapped partway, or unreadable
        return [STATE_STUCK]
    names = _names(folder, [path for path in left if path != folder])
    return names or ([STATE_STUCK] if left else [])

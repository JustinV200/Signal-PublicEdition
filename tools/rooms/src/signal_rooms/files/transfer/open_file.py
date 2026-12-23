"""Open a synced room file in the OS default app, or show it in the file manager.

Part of files/transfer. `resolve_for_open` checks the file on disk at the moment of the click; the
launch functions only ever get the path it returns. Nothing goes through a shell. Placed files
already carry the Mark of the Web (`disk.py`).
"""

import os
import stat
import subprocess
import sys
from pathlib import Path

from signal_rooms.files import (
    FilePathError,
    FileRow,
    FileSync,
    RoomContent,
    check_rel_path,
    has_exec_bit,
    is_executable,
    path_key,
    safe_room_path,
)
from signal_rooms.files.transfer.disk import disk_rel, matches_record
from signal_rooms.programs import program

SHOW_ONLY = "executables can't be opened here, use Show in folder"
NOT_SYNCED = "that file isn't fully synced yet"


class OpenRefused(ValueError):
    """Open or Show was refused; str() says why in words."""


def resolve_for_open(sync: FileSync, content: RoomContent, rel: str, *, show: bool) -> Path:
    """The absolute path to launch for room file `rel`.

    Show needs a file the room holds that is on disk as a plain file. Open also needs it to be
    nothing that runs, and fully synced (as /files/list says, and unchanged on disk since).

    Raises:
        OpenRefused: a check failed, in words.
    """
    try:
        key = path_key(check_rel_path(rel))
        row = next((row for row in sync.rows(content) if path_key(row.path) == key), None)
        if row is None:
            raise OpenRefused("that file isn't in this room")
        record = sync.state.get(key)
        spelled = disk_rel(sync.folder, record.path if record else row.path)
        path = safe_room_path(sync.folder, spelled)  # refuses links on the way
        st = os.lstat(path)
    except FilePathError as error:
        raise OpenRefused(str(error)) from error
    except OSError:
        raise OpenRefused(f"{NOT_SYNCED}, it isn't on this computer") from None
    if not stat.S_ISREG(st.st_mode):
        raise OpenRefused("that isn't a plain file")
    if not show:
        if _runs(row, path, st):
            raise OpenRefused(SHOW_ONLY)
        if not row.synced or not matches_record(path, record):
            raise OpenRefused(NOT_SYNCED)
    return path.absolute()


def _runs(row: FileRow, path: Path, st: os.stat_result) -> bool:
    """True when opening the file could run it."""
    # Windows, asked to open `notes`, may run a `notes.bat` next to it: no suffix, no Open. A
    # "suffix" with a space in it (`v1.0 final`) counts as none.
    bare = sys.platform == "win32" and (not path.suffix or " " in path.suffix)
    return bare or row.executable or is_executable(path.name, has_exec_bit(st))


def _spawn(command: str | list[str]) -> None:
    """Start `command` with no console and no stdio, never through a shell."""
    extra: dict = (
        {"creationflags": getattr(subprocess, "DETACHED_PROCESS", 0)}
        if sys.platform == "win32"
        else {"start_new_session": True}
    )
    null = subprocess.DEVNULL
    subprocess.Popen(command, stdin=null, stdout=null, stderr=null, **extra)  # noqa: S603


def launch_open(path: Path) -> None:
    """Open `path` (from `resolve_for_open`) in the default app.

    Raises:
        OSError: the launch failed.
    """
    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606
    else:
        _spawn([program("open" if sys.platform == "darwin" else "xdg-open"), str(path)])


def launch_show(path: Path) -> None:
    """Show `path` in the file manager: selected on Windows and macOS, its folder on Linux.

    Raises:
        OSError: the launch failed.
    """
    if sys.platform == "win32":
        # One string, not a list: explorer splits an unquoted name at its commas and would open
        # the pieces. A Windows path can't hold a double quote.
        _spawn(f'"{program("explorer.exe")}" /select,"{path}"')
    elif sys.platform == "darwin":
        _spawn([program("open"), "-R", str(path)])
    else:
        _spawn([program("xdg-open"), str(path.parent)])

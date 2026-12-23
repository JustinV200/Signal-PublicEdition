"""Check and read one local file that mail_draft attaches. Pure: no Gmail.

The rules are copied from tools/browser's actions/local_files/checked_read.py
(tools stay standalone, so it isn't imported). A file is read only when all of
these hold:
- before any filesystem call, the path is a plain absolute path whose
  normalized form is inside one of the [uploads] roots. On Windows that means
  a drive-letter path (no UNC share, which would open an SMB connection and
  leak an NTLM handshake, no \\?\\ or \\.\\ prefix, no device name such as CON
  or nul.txt, no ":" past the drive). On Linux and macOS it means a path that
  starts with a single "/", with no ".." part and no NUL byte (a relative path
  or "~" is refused, not expanded);
- no part of it, walked from the root down with lstat before anything
  follows a link, is a symlink, junction or other reparse point;
- it resolves to itself: no 8.3 short name or other redirect on the way;
- it is inside one of the roots (after resolving them);
- no part of it is a vault folder (any folder with "vault" in its name), a
  browser profile (.profile*), a tool's state folder (.state), .ssh or .aws,
  an .env file (.env*, *.env), a key file (.pem, .key, .pfx, id_rsa...) or a
  credential file (credentials*.json, client_secret*.json, token*.json, .netrc,
  .git-credentials), in any letter case;
- it is a regular file with one hard link (a hard link could be a secret
  file under another name), at most max_bytes long.
The file is opened once, and the open file is checked to be the same file the
path checks saw (device and inode), so it can't be swapped in between; its
bytes are what the caller uses, never the path. After the open the path is
resolved again and must still be the same, which narrows (but can't close) a
swap of a folder for a junction between the checks and the open. Refusals
never echo file content.
"""

import mimetypes
import os
import re
import stat
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

from mail_tool.errors import FileRefused

VAULT_MARK = "vault"
STATE_DIR_NAME = ".state"
PROFILE_PREFIX = ".profile"
ENV_NAME = ".env"
KEY_SUFFIXES = frozenset(
    {".pem", ".key", ".pfx", ".p12", ".kdbx", ".ppk", ".jks", ".keystore", ".gpg", ".asc"}
)
KEY_NAME_PREFIXES = ("id_rsa", "id_dsa", "id_ecdsa", "id_ed25519")
# Credential files by name, and folders that hold nothing but credentials.
CREDENTIAL_JSON_PREFIXES = ("credentials", "client_secret", "token")
CREDENTIAL_NAMES = frozenset({".netrc", "_netrc", ".git-credentials"})
CREDENTIAL_DIRS = frozenset({".ssh", ".aws"})
DEFAULT_MIME = "application/octet-stream"
# Python's built-in table, not mimetypes.guess_type: that also reads the Windows
# registry, which maps .csv to application/vnd.ms-excel when Excel is installed.
# The table lacks the Office formats, so they're added here.
_MIME_TABLE = mimetypes.MimeTypes()
_OFFICE_DOCUMENT = "application/vnd.openxmlformats-officedocument"
for _suffix, _subtype in (
    (".docx", "wordprocessingml.document"),
    (".xlsx", "spreadsheetml.sheet"),
    (".pptx", "presentationml.presentation"),
):
    _MIME_TABLE.add_type(f"{_OFFICE_DOCUMENT}.{_subtype}", _suffix)
# On Windows, os.open needs O_BINARY to read bytes unchanged (0 elsewhere).
OPEN_FLAGS = os.O_RDONLY | getattr(os, "O_BINARY", 0)
REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
# "C:\..." or "C:/...": a drive letter, one separator, then not a second one.
DRIVE_PATH_RE = re.compile(r"[A-Za-z]:[\\/](?![\\/])")
# Windows device names, which open a device whatever the folder or extension.
# The same set as download_names.RESERVED_NAMES, superscript digits included.
DEVICE_NAME_RE = re.compile(r"con|prn|aux|nul|conin\$|conout\$|(com|lpt)[0-9¹²³]", re.IGNORECASE)

IS_WINDOWS = os.name == "nt"
NOT_ABSOLUTE_WINDOWS = (
    "refused: give the file's full path on a drive (e.g. C:\\Users\\you\\Signal\\life\\...); "
    "network shares and device paths are never opened"
)
NOT_ABSOLUTE_POSIX = (
    "refused: give the file's full path starting with / (e.g. /home/me/Signal/life/...), "
    "with no .. in it"
)
DEVICE_NAME = "refused: that names a Windows device or a data stream, not a file"
NOT_FOUND = "refused: no such file"
NOT_DIRECT = "refused: the path goes through a link, junction or short name; use the real path"
OUTSIDE_ROOTS = "refused: the file must come from {roots}"
FORBIDDEN = "refused: that file is never attached (vault, profile, .state, .env, key or credential)"
NOT_REGULAR = "refused: not a regular file with a single name"
TOO_BIG = "refused: the attachments together are over the [uploads] max_mb limit"
CHANGED = "refused: the file changed while it was being checked; try again"


class CheckedFile(NamedTuple):
    """A checked file, read into memory.

    Attributes:
        name: Its file name (what the recipient sees).
        data: Its bytes.
        mime: Its MIME type, guessed from the name.
    """

    name: str
    data: bytes
    mime: str


def read_checked_file(
    path: str, roots: Sequence[Path], max_bytes: int, windows: bool = IS_WINDOWS
) -> CheckedFile:
    """Check `path` against the rules (module docstring) and read it once.

    Args:
        path: The path the model gave.
        roots: The folders the file may come from (absolute).
        max_bytes: The size cap for this file.
        windows: Which path rules apply to `path`'s shape; tests set it to try both.

    Raises:
        FileRefused: With the reason the file is refused.
    """
    given = _plain_path(path, windows)
    # Lexical first, so nothing outside the roots is ever touched on disk.
    _ensure_inside(Path(os.path.abspath(given)), [Path(os.path.abspath(root)) for root in roots])
    resolved = _resolve_directly(given)
    _ensure_inside(resolved, [root.resolve() for root in roots])
    if _is_forbidden(resolved):
        raise FileRefused(FORBIDDEN)
    checked = os.lstat(resolved)
    if not stat.S_ISREG(checked.st_mode):
        raise FileRefused(NOT_REGULAR)
    data = _read_same_file(resolved, checked, max_bytes)
    mime = _MIME_TABLE.guess_type(resolved.name)[0] or DEFAULT_MIME
    return CheckedFile(resolved.name, data, mime)


def _plain_path(path: str, windows: bool) -> Path:
    """`path` as a Path, checked without touching the filesystem.

    Raises:
        FileRefused: NOT_ABSOLUTE_* for anything but a plain absolute path of this
            platform, DEVICE_NAME for a Windows device name or a ":" past the drive.
    """
    if "\0" in path:
        raise FileRefused(NOT_ABSOLUTE_WINDOWS if windows else NOT_ABSOLUTE_POSIX)
    if not windows:
        return _plain_posix_path(path)
    if not DRIVE_PATH_RE.match(path):
        raise FileRefused(NOT_ABSOLUTE_WINDOWS)
    given = Path(path)
    for part in given.parts[1:]:
        # Windows reads the name before the first dot, trailing spaces dropped:
        # "nul.txt" and "CON .log" are devices too.
        if ":" in part or DEVICE_NAME_RE.fullmatch(part.split(".")[0].rstrip(" ")):
            raise FileRefused(DEVICE_NAME)
    # abspath is lexical (GetFullPathNameW); it must still give a drive path.
    if not DRIVE_PATH_RE.match(os.path.abspath(given)):
        raise FileRefused(NOT_ABSOLUTE_WINDOWS)
    return given


def _plain_posix_path(path: str) -> Path:
    """A POSIX path that starts with one "/" and has no ".." part.

    Raises:
        FileRefused: NOT_ABSOLUTE_POSIX.
    """
    # "//x" is implementation-defined on POSIX (a network path on some systems).
    if not path.startswith("/") or path.startswith("//") or ".." in path.split("/"):
        raise FileRefused(NOT_ABSOLUTE_POSIX)
    return Path(path)


def _ensure_inside(path: Path, roots: Sequence[Path]) -> None:
    """Refuse `path` unless it is inside one of `roots` (compared folded).

    Raises:
        FileRefused: OUTSIDE_ROOTS.
    """
    if not any(_folded(path).is_relative_to(_folded(root)) for root in roots):
        shown = ", ".join(str(root) for root in roots) or "nowhere (no folders configured)"
        raise FileRefused(OUTSIDE_ROOTS.format(roots=shown))


def _folded(path: Path) -> Path:
    """`path` for comparing: case-insensitive with backslashes on Windows (as-is elsewhere)."""
    return Path(os.path.normcase(path))


def _resolve_directly(given: Path) -> Path:
    """The resolved path (in its real letter case), refusing a redirected one.

    Links are looked for first (_ensure_no_links), since resolve follows them.

    Raises:
        FileRefused: NOT_FOUND, or NOT_DIRECT.
    """
    absolute = Path(os.path.abspath(given))
    _ensure_no_links(absolute)
    try:
        resolved = given.resolve(strict=True)
    except (OSError, RuntimeError):
        raise FileRefused(NOT_FOUND) from None
    # On Windows ":" in the name also refuses an NTFS alternate data stream.
    if _folded(resolved) != _folded(absolute) or (IS_WINDOWS and ":" in resolved.name):
        raise FileRefused(NOT_DIRECT)
    return resolved


def _ensure_no_links(absolute: Path) -> None:
    """lstat each part of `absolute` from the drive root down; refuse a link or reparse point.

    Top-down, so the first link stops the walk before any later lstat goes
    through it (lstat follows links in the folders above the last part).

    Raises:
        FileRefused: NOT_FOUND, or NOT_DIRECT.
    """
    for part in [*reversed(absolute.parents), absolute]:
        try:
            info = os.lstat(part)
        except OSError:
            raise FileRefused(NOT_FOUND) from None
        is_reparse = getattr(info, "st_file_attributes", 0) & REPARSE_POINT
        if stat.S_ISLNK(info.st_mode) or is_reparse:
            raise FileRefused(NOT_DIRECT)


def _is_forbidden(resolved: Path) -> bool:
    """True for a vault, profile, .state, .ssh or .aws folder, or an .env, key or
    credential file (any case)."""
    *folders, name = (part.lower() for part in resolved.parts)
    for part in [*folders, name]:
        if part == STATE_DIR_NAME or part.startswith((PROFILE_PREFIX, ENV_NAME)):
            return True
        if part.endswith(ENV_NAME):
            return True
    if any(VAULT_MARK in folder or folder in CREDENTIAL_DIRS for folder in folders):
        return True
    if name in CREDENTIAL_NAMES:
        return True
    if name.endswith(".json") and name.startswith(CREDENTIAL_JSON_PREFIXES):
        return True
    return resolved.suffix.lower() in KEY_SUFFIXES or name.startswith(KEY_NAME_PREFIXES)


def _read_same_file(resolved: Path, checked: os.stat_result, max_bytes: int) -> bytes:
    """Open `resolved` once, make sure it is the file `checked` describes, and read it.

    Raises:
        FileRefused: NOT_REGULAR, TOO_BIG or CHANGED.
    """
    try:
        descriptor = os.open(resolved, OPEN_FLAGS)
    except OSError:
        raise FileRefused(NOT_FOUND) from None
    with os.fdopen(descriptor, "rb") as opened:
        info = os.fstat(opened.fileno())
        if (info.st_dev, info.st_ino) != (checked.st_dev, checked.st_ino):
            raise FileRefused(CHANGED)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise FileRefused(NOT_REGULAR)
        if info.st_size > max_bytes:
            raise FileRefused(TOO_BIG)
        data = opened.read(max_bytes + 1)
    # Narrows a folder swapped for a junction between the checks and the open.
    try:
        is_same_path = _folded(resolved.resolve(strict=True)) == _folded(resolved)
    except (OSError, RuntimeError):
        is_same_path = False
    if not is_same_path:
        raise FileRefused(CHANGED)
    if len(data) > max_bytes:  # it grew after the size check
        raise FileRefused(TOO_BIG)
    return data

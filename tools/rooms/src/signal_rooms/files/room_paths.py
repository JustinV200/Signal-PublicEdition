"""Which relative paths may sync, and safe absolute paths inside a room folder.

Part of files/. The rules apply on every platform: a Linux member can't post a path a Windows
member can't hold, or one that steers git or the room agent. A path that fails them is never
scanned, never posted and never parsed from a peer.
"""

import os
import re
import stat
import unicodedata
from fnmatch import fnmatchcase
from pathlib import Path

from signal_rooms.checks import has_control_chars
from signal_rooms.store import WINDOWS_RESERVED

MAX_PATH_CHARS = 400
MAX_SEGMENT_CHARS = 255
MAX_DEPTH = 32
# Names that steer git or the room agent, at any depth. claude.local.md is the same steering
# threat as CLAUDE.md.
REFUSED_NAMES = frozenset({".git", ".claude", ".mcp.json", "claude.md", "claude.local.md"})
# Room files that aren't shared files (first segment only).
EXCLUDED_TOP = frozenset(
    {"log", "intents", "chat.md", "agent.md", "room.json", "source-of-truth.md"}
)
# Editor, download and OS junk. ".signal-*" is reserved for our own temp files (U23 downloads).
TEMP_PATTERNS = (
    "*.tmp",
    "*.temp",
    "*.swp",
    "*.swo",
    "*~",
    "~$*",
    ".~lock.*",
    ".#*",
    "*.part",
    "*.partial",
    "*.crdownload",
    ".ds_store",
    "thumbs.db",
    "desktop.ini",
    ".signal-*",
)
_SHORT_NAME = re.compile(r"~\d")  # 8.3 aliases such as CLAUDE~1.MD
_ILLEGAL = set('<>:"|?*\\')  # the ":" covers drive letters and NTFS streams


class FilePathError(ValueError):
    """A path that may not sync or be written."""


def _check_text(rel: str) -> None:
    """Whole-string rules: size, NFC, control and illegal characters, leading slash."""
    if not rel or len(rel) > MAX_PATH_CHARS:
        raise FilePathError(f"a path must be 1 to {MAX_PATH_CHARS} characters")
    if unicodedata.normalize("NFC", rel) != rel:
        raise FilePathError("a path must be NFC-normalized")
    if has_control_chars(rel) or _ILLEGAL & set(rel):
        raise FilePathError("a path has a control or illegal character")
    if rel.startswith("/"):
        raise FilePathError("a path must be relative")


def _check_segment(segment: str) -> None:
    """Per-segment rules: dots, trailing dots/spaces, short names, device and refused names."""
    # the folded name is what lists and keys show, and folding can triple its length
    folded = segment.casefold()
    if segment in ("", ".", "..") or len(folded) > MAX_SEGMENT_CHARS:
        raise FilePathError("a path has an empty, dot or too long part")
    if segment.startswith(" ") or segment.endswith((".", " ")) or _SHORT_NAME.search(segment):
        raise FilePathError(
            "a path part starts with a space, ends in a dot or space, or is an 8.3 short name"
        )
    if folded.partition(".")[0].rstrip(" ") in WINDOWS_RESERVED:
        raise FilePathError("a path uses a reserved device name")
    if folded in REFUSED_NAMES:
        raise FilePathError("a path uses a name that steers git or the room agent")
    if any(fnmatchcase(folded, pattern) for pattern in TEMP_PATTERNS):
        raise FilePathError("a path is a temporary or system file")


def check_rel_path(rel: object) -> str:
    """Return `rel` unchanged if it may sync.

    Raises:
        FilePathError: it may not, in words (see the refusals above).
    """
    if not isinstance(rel, str):
        raise FilePathError("a path must be text")
    _check_text(rel)
    segments = rel.split("/")
    if len(segments) > MAX_DEPTH:
        raise FilePathError(f"a path is deeper than {MAX_DEPTH} folders")
    for segment in segments:
        _check_segment(segment)
    if segments[0].casefold() in EXCLUDED_TOP:
        raise FilePathError("that top-level name isn't a shared file")
    return rel


def path_key(rel: str) -> str:
    """The comparison key of an already-checked path: NFC, each segment casefolded."""
    return "/".join(seg.casefold() for seg in unicodedata.normalize("NFC", rel).split("/"))


def is_under(key: str, folder: str) -> bool:
    """True when path key `key` is `folder` or inside it."""
    return key == folder or key.startswith(folder + "/")


def is_link_or_reparse(st: os.stat_result) -> bool:
    """True for a symlink or a Windows reparse point (junction, mount point, placeholder)."""
    reparse = getattr(st, "st_file_attributes", 0) & getattr(
        stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0
    )
    return stat.S_ISLNK(st.st_mode) or bool(reparse)


def safe_room_path(room_folder: Path, rel: str) -> Path:
    """The absolute path for `rel` in the room folder, refusing links on the way.

    For U23, called right before every write. It creates nothing: U23 must create parent
    folders with `mkdir` (never links), write to a `.signal-part-*` temp in the same folder,
    call this again, then `os.replace`.

    Raises:
        FilePathError: the path may not sync, a part is a link or reparse point, a non-final
            part isn't a folder, or the result leaves the room folder.
    """
    segments = check_rel_path(rel).split("/")
    target = room_folder.joinpath(*segments)
    current = room_folder
    for index, segment in enumerate(segments):
        current = current / segment
        try:
            st = os.lstat(current)
        except FileNotFoundError:
            break
        if is_link_or_reparse(st):
            raise FilePathError("a path goes through a link")
        if index < len(segments) - 1 and not stat.S_ISDIR(st.st_mode):
            raise FilePathError("a path goes through a file")
    if not target.resolve().is_relative_to(room_folder.resolve()):
        raise FilePathError("a path leaves the room folder")
    return target

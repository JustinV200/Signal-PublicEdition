"""Saving a received attachment: a safe name from the sender's, the type allowlist, the write.

The attachment's file name is written by the sender, so it is untrusted. Only
its extension is used (checked against the allowlist): the saved file gets a
neutral name the caller builds, so no sender text reaches the model unwrapped
through the path. safe_file_name still cleans the name first, so bidi and
zero-width characters can't disguise the extension ("lab<RLO>fdp.exe"). The
name rules are copied from tools/browser's downloads/file_names.py (tools stay
standalone). On Windows, saved files get the mark of the web, so Office opens them in
Protected View. Nothing here opens or runs a file.
"""

import logging
import os
import re
import unicodedata
from collections.abc import Sequence
from pathlib import Path

from mail_tool.errors import FileRefused

logger = logging.getLogger(__name__)

# Path separators and Windows' forbidden characters (":" also opens an NTFS stream).
UNSAFE_CHARACTERS = re.compile(r'[<>:"/\\|?*]')
# Control, format (bidi, zero-width) and line/paragraph separator characters.
UNSAFE_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp"})
REPLACEMENT = "_"
FALLBACK_NAME = "attachment"
MAX_NAME_CHARS = 120
# Longer "extensions" are just part of the name, so truncation may cut them.
MAX_SUFFIX_CHARS = 16
MAX_CLASHES = 1000
# Windows device names: "CON", "con.txt" and "COM1.tar.gz" all open the device.
# checked_read.DEVICE_NAME_RE matches the same set.
_DEVICES = ("CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$")
_NUMBERED = ("COM", "LPT")
_DIGITS = (*"0123456789", "¹", "²", "³")
RESERVED_NAMES = frozenset(_DEVICES) | {prefix + digit for prefix in _NUMBERED for digit in _DIGITS}
# Zone 3 is the Internet zone, what browsers and Outlook mark downloads with.
ZONE_STREAM = ":Zone.Identifier"
ZONE_TEXT = "[ZoneTransfer]\r\nZoneId=3\r\n"

# Never names the refused suffix: it's sender text.
NOT_ALLOWED = "refused: that file type isn't saved; [downloads] extensions allows {allowed}"


def safe_file_name(suggested: str) -> str:
    """Turn the sender's attachment name into one plain file name.

    Returns:
        A name with no path separators, forbidden, control or format characters,
        no leading or trailing dots or spaces (so no "." or ".."), not a Windows
        device name, at most MAX_NAME_CHARS long. FALLBACK_NAME when nothing is left.
    """
    name = UNSAFE_CHARACTERS.sub(REPLACEMENT, suggested)
    name = "".join(
        REPLACEMENT if unicodedata.category(char) in UNSAFE_CATEGORIES else char for char in name
    )
    name = _truncate(name.strip(" ."))
    if not name:
        return FALLBACK_NAME
    # Windows ignores trailing spaces before the first dot: "CON .txt" is CON too.
    if name.split(".", 1)[0].rstrip(" ").upper() in RESERVED_NAMES:
        name = REPLACEMENT + name
    return name


def allowed_suffix(name: str, extensions: Sequence[str]) -> str:
    """The name's last suffix, lower-cased, if it is on the allowlist.

    Returns:
        The suffix, e.g. ".pdf".

    Raises:
        FileRefused: NOT_ALLOWED, which never names the suffix (sender text).
    """
    suffix = Path(name).suffix.lower()
    if suffix not in extensions:
        raise FileRefused(NOT_ALLOWED.format(allowed=" ".join(extensions) or "nothing"))
    return suffix


def save_new_file(folder: Path, name: str, data: bytes) -> Path:
    """Write `data` to a new file in `folder`, adding " (1)", " (2)"... on a clash.

    The file is created exclusively, so nothing already there is overwritten.

    Args:
        folder: The downloads folder (created if missing).
        name: A name from safe_file_name.
        data: The attachment's bytes.

    Returns:
        The new file's path, always directly inside `folder`.

    Raises:
        FileRefused: The name would land outside `folder`, or MAX_CLASHES names are taken.
        OSError: The folder can't be written.
    """
    folder.mkdir(parents=True, exist_ok=True)
    real_folder = folder.resolve()
    stem, suffix = _split_suffix(name)
    for counter in range(MAX_CLASHES):
        candidate = folder / (name if counter == 0 else f"{stem} ({counter}){suffix}")
        if candidate.resolve().parent != real_folder:
            raise FileRefused("refused: the attachment's name leaves the downloads folder")
        try:
            with candidate.open("xb") as file:
                file.write(data)
        except FileExistsError:
            continue
        _mark_from_internet(candidate)
        return candidate
    raise FileRefused(f"refused: {MAX_CLASHES} saved files already use this name")


def _mark_from_internet(path: Path) -> None:
    """Add the mark of the web (Windows/NTFS only); a failure is logged, the file is still saved."""
    if os.name != "nt":
        return  # elsewhere ":Zone.Identifier" would just make a second file with that name
    try:
        Path(str(path) + ZONE_STREAM).write_text(ZONE_TEXT, encoding="ascii")
    except OSError as error:
        logger.warning("couldn't mark %s as from the internet: %s", path.name, error)


def _split_suffix(name: str) -> tuple[str, str]:
    """("notes", ".pdf") for "notes.pdf"; no suffix for long or dot-free endings."""
    suffix = Path(name).suffix
    if len(suffix) > MAX_SUFFIX_CHARS:
        return name, ""
    return name[: len(name) - len(suffix)], suffix


def _truncate(name: str) -> str:
    """Cut an over-long name, keeping its suffix, and re-strip what the cut exposed."""
    if len(name) <= MAX_NAME_CHARS:
        return name
    stem, suffix = _split_suffix(name)
    return (stem[: MAX_NAME_CHARS - len(suffix)].rstrip(" .") + suffix).strip(" .")

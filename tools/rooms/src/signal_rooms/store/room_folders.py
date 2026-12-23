"""Room name to folder name: safe on Windows and Linux, and never clashing in the rooms home.

`folder_name` strips what the OS refuses (control and format characters, the characters
`<>:"/|?*` and backslash, reserved device names, trailing dots and spaces). `unique_folder`
adds " (2)", " (3)"... on a clash, comparing case-insensitively because Windows does.
"""

import unicodedata
from collections.abc import Iterable
from pathlib import Path

# Device names Windows reserves, with or without an extension (CON.txt is reserved too).
WINDOWS_RESERVED = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {f"com{n}" for n in "123456789¹²³"}
    | {f"lpt{n}" for n in "123456789¹²³"}
)
ILLEGAL_CHARS = '<>:"/\\|?*'  # includes the backslash
FALLBACK_NAME = "Room"
MAX_FOLDER_CHARS = 64
DROPPED_CATEGORIES = frozenset({"Cc", "Cf", "Cs"})


def folder_name(room_name: str) -> str:
    """A safe folder name for `room_name` (never empty, at most 64 characters)."""
    text = unicodedata.normalize("NFC", room_name)
    text = "".join(c for c in text if unicodedata.category(c) not in DROPPED_CATEGORIES)
    text = "".join("_" if c in ILLEGAL_CHARS else c for c in text)
    text = text[:MAX_FOLDER_CHARS].strip(" ").rstrip(". ")
    if not text:
        return FALLBACK_NAME
    stem, dot, rest = text.partition(".")
    if stem.rstrip(" ").casefold() in WINDOWS_RESERVED:
        return f"{stem}_{dot}{rest}"
    return text


def unique_folder(home: Path, room_name: str, taken: Iterable[str] = ()) -> Path:
    """`home / <name>` where the name clashes with nothing in `home` or `taken`.

    Creates nothing. Args: `home` is the rooms home (may not exist yet); `taken` are folder
    names to treat as used (rooms not created on disk yet).
    """
    used = {name.casefold() for name in taken}
    if home.is_dir():
        used |= {entry.name.casefold() for entry in home.iterdir()}
    base = folder_name(room_name)
    name, number = base, 1
    while name.casefold() in used:
        number += 1
        name = f"{base} ({number})"
    return home / name

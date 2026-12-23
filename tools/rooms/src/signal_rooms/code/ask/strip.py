"""Take local paths (the ask folder, the temp and home folders) out of an agent's answer.

Part of code/ask. Such paths hold the member's user name. Best effort: it knows the ways a path
is normally written, not every way an agent could be told to spell one out. The text is hostile
and Python's regex holds the GIL, so every search here has to stay linear in its length.
"""

import re
from pathlib import Path, PurePath
from urllib.parse import quote

# One path separator, plain or percent-encoded.
_SEP = r"(?:[\\/]|%5c|%2f)"
# How far before the folder's name the start of its path is looked for (more than MAX_PATH).
_LOOK_BACK = 300
# Ends a path when reading backwards: a line end, a character no path holds, " / " in prose, or
# a colon that isn't a drive's or a scheme's.
_BARRIER = re.compile(r"[\n\"<>|*?`]|[\\/](?=\s)|:(?![\\/]|%5c|%2f)", re.IGNORECASE)
_PATH_START = re.compile(
    rf"(?:file:/*)?\b[a-z](?::|%3a)|file:/*|(?<![\w.])(?={_SEP})", re.IGNORECASE
)
# What goes with the folder's name: its `tree` subfolder and the separators after it.
_FOLDER_END = re.compile(rf"(?:{_SEP}+tree(?![\w.-]))?{_SEP}*", re.IGNORECASE)


def _path_start(text: str, floor: int, end: int) -> int:
    """Where the path leading to position `end` begins, not before `floor`; `end` if nowhere."""
    window = text[max(floor, end - _LOOK_BACK) : end]
    barrier = 0
    for found in _BARRIER.finditer(window):
        barrier = found.end()
    start = _PATH_START.search(window, barrier)
    return end - len(window) + start.start() if start else end


def _strip_folder(text: str, name: str) -> str:
    """`text` without the folder `name` and whatever path leads to it."""
    pieces, done = [], 0
    for found in re.finditer(re.escape(name), text, re.IGNORECASE):
        pieces.append(text[done : _path_start(text, done, found.start())])
        done = _FOLDER_END.match(text, found.end()).end()
    return "".join(pieces) + text[done:]


def _segment(name: str) -> str:
    """A pattern for one folder name: as is, percent-encoded, or as its 8.3 short name."""
    forms = {re.escape(name), re.escape(quote(name))}
    stem = name.replace(" ", "").replace(".", "")
    if len(name) > 8 or stem != name:
        forms.add(re.escape(stem[:6]) + r"~\d")
    return f"(?:{'|'.join(sorted(forms))})"


def _prefix_pattern(folder: PurePath) -> str | None:
    """A pattern for the absolute path `folder`; None for a root, which names nobody."""
    names = list(folder.parts[1:])
    if not names:
        return None
    body = f"{_SEP}+".join(_segment(name) for name in names)
    drive = re.fullmatch(r"([A-Za-z]):", folder.drive)
    if drive is None:
        return rf"{_SEP}{body}"
    letter = drive.group(1)
    # "C:\..." and the "/c/..." form of Git Bash. Each starts with one fixed thing, never a run.
    return rf"(?:\b{letter}(?::|%3a)|{_SEP}{letter}(?={_SEP})){_SEP}+{body}"


def _user_pattern(home: PurePath) -> str | None:
    """A pattern for "Users/<name>" with no drive before it, wrapped after a separator or not."""
    if not home.parent.name:
        return None  # a home right under the root: its name alone is too common a word
    gap = rf"(?:{_SEP}(?:\r?\n)?)+"  # each round starts with a separator, so it stays linear
    return rf"{_segment(home.parent.name)}{gap}{_segment(home.name)}(?![\w-]){_SEP}*"


def strip_paths(text: str, folder: Path) -> str:
    """`text` without paths to the ask folder `folder`, the temp folder around it or home.

    The folder's name is unique, so whatever path leads to it goes too. The temp and home
    prefixes go as well: they cover a wrapped line or a shortened folder name. Either slash,
    doubled backslashes, any letter case, percent-encoding, "/c/" and 8.3 short names. Last,
    "Users/<name>" goes even without a drive (a share path, or a line wrapped after "Users/").
    """
    text = _strip_folder(text, folder.name)
    roots = {folder.parent, Path.home()}
    roots |= {root.resolve() for root in roots}  # the long form of a short temp path
    # Longest first: the temp folder is usually inside home and has to go as a whole.
    for root in sorted(roots, key=lambda path: len(str(path)), reverse=True):
        pattern = _prefix_pattern(root)
        if pattern:
            text = re.sub(rf"{pattern}(?![\w-]){_SEP}*", "", text, flags=re.IGNORECASE)
    user = _user_pattern(Path.home())
    return re.sub(user, "", text, flags=re.IGNORECASE) if user else text

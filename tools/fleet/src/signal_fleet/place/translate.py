"""The old PC's folders written as the new PC's: paths, JSON settings and Claude's folder names."""

import json
import re
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath

from signal_fleet.move import Roots

WINDOWS = "win32"
# A drive letter not after another letter (so not "https://"), or a backslash before a name.
_WINDOWS_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|\\[A-Za-z0-9_$.~-]")
_DRIVE_OR_SHARE = re.compile(r"[A-Za-z]:|\\\\")

Pairs = tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Translated:
    """A JSON file in the new PC's terms.

    `paths` are (key, translated path) pairs, to look for once everything is placed; `leftover`
    holds the keys of values that still look like the old platform's.
    """

    data: bytes
    paths: tuple[tuple[str, str], ...]
    leftover: tuple[str, ...]


def path_pairs(old: Roots, new: Roots) -> Pairs:
    """(old folder, new folder) for the checkout, the folder around it and home, longest first."""
    old_path = PureWindowsPath if old.platform == WINDOWS else PurePosixPath
    new_path = PureWindowsPath if new.platform == WINDOWS else PurePosixPath
    pairs = [
        (old.repo_root, new.repo_root),
        (str(old_path(old.repo_root).parent), str(new_path(new.repo_root).parent)),
        (old.home, new.home),
    ]
    first = {}
    for source, target in pairs:
        first.setdefault(source, target)
    return tuple(sorted(first.items(), key=lambda pair: len(pair[0]), reverse=True))


def _pieces(path: str, windows: bool) -> list[str]:
    return re.split(r"[\\/]", path) if windows else path.split("/")


def map_path(value: str, pairs: Pairs, new_platform: str) -> str | None:
    """`value` on the new PC, or None when it isn't below any of the old folders."""
    for old, new in pairs:
        windows = bool(_DRIVE_OR_SHARE.match(old))
        fold = str.casefold if windows else str
        root = _pieces(old, windows)
        while len(root) > 1 and not root[-1]:
            root.pop()
        pieces = _pieces(value, windows)
        if len(pieces) < len(root) or list(map(fold, pieces[: len(root)])) != list(map(fold, root)):
            continue
        rest = pieces[len(root) :]
        if not rest:
            return new
        separator = "\\" if new_platform == WINDOWS else "/"
        return new.rstrip("\\/") + separator + separator.join(rest)
    return None


def looks_foreign(value: str, old_platform: str) -> bool:
    """Whether `value` is written the way only the old PC's platform writes a path."""
    if old_platform == WINDOWS:
        return bool(_WINDOWS_PATH.search(value))
    return value.startswith("/")


class _Walk:
    def __init__(self, pairs: Pairs, old_platform: str, new_platform: str) -> None:
        self.pairs, self.old, self.new = pairs, old_platform, new_platform
        self.cross = (old_platform == WINDOWS) != (new_platform == WINDOWS)
        self.paths: list[tuple[str, str]] = []
        self.leftover: list[str] = []
        self.changed = False

    def text(self, value: str, key: str) -> str:
        mapped = map_path(value, self.pairs, self.new)
        if mapped is None:
            if self.cross and looks_foreign(value, self.old):
                self.leftover.append(key)
            return value
        self.paths.append((key, mapped))
        self.changed = self.changed or mapped != value
        return mapped

    def value(self, value, key: str):
        if isinstance(value, str):
            return self.text(value, key)
        if isinstance(value, list):
            return [self.value(item, f"{key}[{n}]") for n, item in enumerate(value)]
        if not isinstance(value, dict):
            return value
        result = {}
        for name, item in value.items():
            # A key that is a path must not be quoted in a checklist line.
            label = "<a path>" if re.search(r"[\\/]", name) else name
            below = f"{key}.{label}" if key else label
            new_name = self.text(name, below)
            # Two spellings of one folder must not end as one key: the second stays as it was.
            result[name if new_name in result else new_name] = self.value(item, below)
        return result


def translate_json(data: bytes, pairs: Pairs, old_platform: str, new_platform: str) -> Translated:
    """Every string (value or key) below an old folder, moved below the new one.

    A file that isn't JSON comes back unchanged, with one leftover.
    """
    try:
        parsed = json.loads(data.decode("utf-8-sig"))
    except ValueError:
        return Translated(data, (), ("(not readable as JSON)",))
    walk = _Walk(pairs, old_platform, new_platform)
    result = walk.value(parsed, "")
    if walk.changed:
        indent = 2 if b"\n" in data.strip() else None
        text = json.dumps(result, indent=indent, ensure_ascii=False)
        data = (text + ("\n" if data.endswith(b"\n") else "")).encode("utf-8", "surrogatepass")
    return Translated(data, tuple(walk.paths), tuple(walk.leftover))


def _encoded(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", path.rstrip("\\/"))


def project_folder(name: str, pairs: Pairs) -> str:
    """Claude Code's folder for a project (its path, odd characters as "-"), at its new path."""
    for old, new in pairs:
        fold = str.casefold if _DRIVE_OR_SHARE.match(old) else str
        source = _encoded(old)
        if fold(name) == fold(source) or fold(name).startswith(fold(source) + "-"):
            return _encoded(new) + name[len(source) :]
    return name

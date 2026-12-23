"""One stretch of the exclude list, matched the way restic matches it, and how a path is written
into it. Used by `excludes.Excludes`.
"""

import fnmatch
import os
from collections.abc import Iterable
from pathlib import Path

_WILDCARDS = "*?["
_ESCAPES = str.maketrans({"[": "[[]", "*": "[*]", "?": "[?]"})


def is_literal(path: Path) -> bool:
    """Whether `path` can be written into the exclude file as itself.

    restic trims each line and, except on Windows, reads `\\` as an escape.
    """
    return escaped(path) == str(path)


def escaped(path: Path) -> str | None:
    """`path` as a pattern that matches only itself, or None if no line can say it."""
    text = str(path)
    if os.sep != "\\" and "\\" in text:
        return None
    if text != text.strip() or "\n" in text or "\r" in text:
        return None
    return text.translate(_ESCAPES)


class Rules:
    """The rules of one stretch of the file, indexed so that hundreds of single paths don't
    each cost a comparison per file.
    """

    def __init__(self) -> None:
        self.count = 0
        # Full paths without a wildcard, by the path.
        self._paths: dict[tuple[str, ...], list[tuple]] = {}
        # Full paths whose only wildcard is in the last component, by the folder.
        self._folders: dict[tuple[str, ...], list[tuple]] = {}
        self._others: list[tuple] = []

    def add(self, pattern: str, reason: str) -> None:
        keep = pattern.startswith("!")
        text = pattern.removeprefix("!")
        folded = os.path.normcase(text)
        comps = Path(folded).parts if os.sep in folded else (folded,)
        deep = len(comps) == 3 and comps[1] == "**"
        if deep:
            # restic minds case, and `.PNG` is a name people's cameras and tools really use.
            comps = (comps[0], "**", Path(text).name)
        rule = (self.count, keep, reason, comps)
        self.count += 1
        is_wild = [any(char in comp for char in _WILDCARDS) for comp in comps]
        if len(comps) > 1 and not any(is_wild):
            self._paths.setdefault(comps, []).append(rule)
        elif len(comps) > 1 and not deep and not any(is_wild[:-1]):
            self._folders.setdefault(comps[:-1], []).append(rule)
        else:
            self._others.append(rule)

    def hits(self, comps: tuple[str, ...], name: str) -> Iterable[tuple]:
        """Every rule that hits this very path. `name` is its last component as written."""
        yield from self._paths.get(comps, ())
        for rule in self._folders.get(comps[:-1], ()):
            if fnmatch.fnmatchcase(comps[-1], rule[3][-1]):
                yield rule
        for rule in self._others:
            pattern = rule[3]
            if len(pattern) == 1:
                hit = fnmatch.fnmatchcase(comps[-1], pattern[0])
            elif len(pattern) == 3 and pattern[1] == "**":
                hit = fnmatch.fnmatchcase(name, pattern[2]) and pattern[0] in comps[:-1]
            else:
                hit = len(pattern) == len(comps) and all(map(fnmatch.fnmatchcase, comps, pattern))
            if hit:
                yield rule

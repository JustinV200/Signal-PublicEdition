"""Merging the old PC's .env into the new one's: the new PC's lines stay, missing keys are added."""

import re
from dataclasses import dataclass

from signal_fleet.place.translate import WINDOWS, Pairs, looks_foreign, map_path

_ASSIGNMENT = re.compile(r"(\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.]*)\s*=)(.*)", re.DOTALL)


@dataclass(frozen=True)
class MergedEnv:
    """The new file, how many keys were added, and the keys still naming an old folder."""

    data: bytes
    added: int
    leftover: tuple[str, ...]


def _lines(data: bytes) -> list[str]:
    text = data.decode("utf-8-sig", "surrogateescape")
    return text.replace("\r\n", "\n").rstrip("\n").split("\n") if text else []


def _assignments(lines: list[str]) -> dict[str, tuple[str, str]]:
    """key -> (everything up to "=", the value as written); a quoted value may span lines."""
    found = {}
    rest = iter(lines)
    for line in rest:
        match = _ASSIGNMENT.fullmatch(line)
        if not match:
            continue
        prefix, key, value = match.groups()
        quote = value.lstrip()[:1]
        if quote in ('"', "'") and value.count(quote) < 2:
            for more in rest:
                value += "\n" + more
                if quote in more:
                    break
        found[key] = (prefix, value)
    return found


def _translated(value: str, pairs: Pairs, new_platform: str) -> tuple[str, str]:
    """The value with its path moved, and the bare value that was looked at."""
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        quote, bare, tail = text[0], text[1:-1], ""
    else:
        quote = ""
        bare = re.split(r"\s+#", text)[0]
        tail = text[len(bare) :]
    mapped = map_path(bare, pairs, new_platform)
    return (value if mapped is None else f"{quote}{mapped}{quote}{tail}"), bare


def merge_env(
    own: bytes | None, old: bytes, pairs: Pairs, old_platform: str, new_platform: str
) -> MergedEnv:
    """This PC's .env plus the keys only the old one has, their paths translated.

    Lines end with LF off Windows.
    """
    lines = _lines(own or b"")
    have = _assignments(lines)
    added, leftover = [], []
    for key, (prefix, value) in _assignments(_lines(old)).items():
        if key in have:
            continue
        new_value, bare = _translated(value, pairs, new_platform)
        cross = (old_platform == WINDOWS) != (new_platform == WINDOWS)
        if new_value == value and cross and looks_foreign(bare, old_platform):
            leftover.append(key)
        added.append(prefix + new_value)
    if new_platform == WINDOWS and own is not None and not added:
        return MergedEnv(own, 0, ())
    newline = "\r\n" if new_platform == WINDOWS and b"\r\n" in (own or b"") else "\n"
    text = "".join(line + "\n" for line in lines + added).replace("\n", newline)
    return MergedEnv(text.encode("utf-8", "surrogateescape"), len(added), tuple(leftover))

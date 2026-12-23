"""A tiny TOML line scanner: where a section's body and a key's value sit in the text.

Just enough to replace one value in place and keep every comment around it. The text
must already parse with tomllib, so strings and brackets are well formed; the scanner
only has to skip multi-line arrays correctly (a `[` inside one is not a section header).
"""

import re
from dataclasses import dataclass

from browser_tool.rules.writer.errors import RulesWriteError

_HEADER = re.compile(r"[ \t]*\[(?!\[)[ \t]*([A-Za-z0-9_.-]+)[ \t]*\][ \t]*(?:#.*)?$")
_BARE_OR_QUOTED = r"""(?:[A-Za-z0-9_-]+|"[^"\n]*"|'[^'\n]*')"""
_KEY_LINE = re.compile(
    rf"[ \t]*({_BARE_OR_QUOTED}(?:[ \t]*\.[ \t]*{_BARE_OR_QUOTED})*)[ \t]*=[ \t]*"
)
_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+$")
_TRIPLE_QUOTES = ('"""', "'''")
MULTI_LINE_WORDS = "multi-line strings aren't supported"


@dataclass(frozen=True)
class Entry:
    """One top-level line group: a header or a `key = value` (a value may span lines).

    `name` is the header's table name or the key's bare name; None when the line is a
    form the editor doesn't edit (an array of tables, a quoted or dotted key).
    """

    is_header: bool
    name: str | None
    line_start: int
    value_start: int
    value_end: int
    line_end: int


def _skip_string(text: str, i: int) -> int:
    """Index just past the string starting at text[i] (a quote on a single line)."""
    quote = text[i]
    i += 1
    while i < len(text) and text[i] != quote:
        if text[i] == "\n":
            raise RulesWriteError(MULTI_LINE_WORDS)
        i += 2 if quote == '"' and text[i] == "\\" else 1
    if i >= len(text):
        raise RulesWriteError(MULTI_LINE_WORDS)
    return i + 1


def _line_end(text: str, i: int) -> int:
    newline = text.find("\n", i)
    return len(text) if newline == -1 else newline + 1


def value_end(text: str, start: int) -> int:
    """Index just past the value that begins at `start` (trailing spaces and comment excluded).

    Raises:
        RulesWriteError: A multi-line string, which this scanner doesn't support.
    """
    depth, i = 0, start
    while i < len(text):
        ch = text[i]
        if ch in "\"'":
            # A triple quote anywhere in the value (even inside an array) is a multi-line string.
            if text.startswith(_TRIPLE_QUOTES, i):
                raise RulesWriteError(MULTI_LINE_WORDS)
            i = _skip_string(text, i)
            continue
        if ch == "#":
            # A comment ends a scalar; inside brackets it just runs to the line end.
            if depth == 0:
                break
            i = _line_end(text, i)
            continue
        if ch == "\n" and depth == 0:
            break
        depth += ch in "[{"
        depth -= ch in "]}"
        i += 1
        if depth == 0 and ch in "]}":
            return i
    while i > start and text[i - 1] in " \t\r":
        i -= 1
    return i


def scan(text: str) -> list[Entry]:
    """Every header and key line group of `text`, in order."""
    entries: list[Entry] = []
    i = 0
    while i < len(text):
        end = _line_end(text, i)
        line = text[i:end].rstrip("\r\n")
        header = _HEADER.fullmatch(line)
        key = _KEY_LINE.match(line)
        if header:
            entries.append(Entry(True, header.group(1), i, end, end, end))
        elif line.lstrip().startswith("["):
            entries.append(Entry(True, None, i, end, end, end))
        elif key:
            start = i + key.end()
            stop = value_end(text, start)
            end = _line_end(text, stop)
            name = key.group(1) if _BARE_KEY.match(key.group(1)) else None
            entries.append(Entry(False, name, i, start, stop, end))
        i = end
    return entries


def find_section(text: str, name: str) -> tuple[int, int] | None:
    """(body start, body end) of `[name]`: after its header line up to the next header or EOF."""
    entries = scan(text)
    for index, entry in enumerate(entries):
        if entry.is_header and entry.name == name:
            later = (e.line_start for e in entries[index + 1 :] if e.is_header)
            return entry.line_end, next(later, len(text))
    return None


def find_value_span(text: str, section: tuple[int, int], key: str) -> tuple[int, int] | None:
    """(start, end) of `key`'s value inside the section body, or None when it has no such key."""
    for entry in scan(text):
        inside = section[0] <= entry.line_start < section[1]
        if inside and not entry.is_header and entry.name == key:
            return entry.value_start, entry.value_end
    return None


def last_key_line_end(text: str, section: tuple[int, int]) -> int:
    """Where a new key goes: after the section's last key line, else at the body start."""
    ends = [
        e.line_end
        for e in scan(text)
        if not e.is_header and section[0] <= e.line_start < section[1]
    ]
    return max(ends, default=section[0])

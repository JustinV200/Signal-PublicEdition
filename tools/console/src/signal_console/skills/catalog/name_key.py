"""Refuses a SKILL.md frontmatter another reader could take differently than parse_frontmatter.

parse_frontmatter reads only plain column-0 `key: value` lines, but the CLI reads
the block as YAML, which also takes indented blocks, quoted keys (with escapes),
`name :`, `? name`, flow mappings, merge keys, tags and duplicate keys. Rather
than parse YAML, the skill import (skills/imports) only admits a block made of
lines whose meaning both readers agree on, with at most one `name:` key. Claude Code
ends the block at the first `---`, even inside a line, so no line in it may hold one.
The name's own value isn't judged here: the import holds it to a strict rule
(refuse_more_than_a_skill in skills/imports/sources), since YAML reads some plain values
as numbers. (The CLI shows a skill command under frontmatter `name`, and the folder's
name also works.) Anything else is refused, never rewritten.
"""

import re

_FENCE = "---"
# A plain top-level key line: an ASCII key at column 0, then ":" and a space, tab or nothing.
_KEY_LINE = re.compile(r"([A-Za-z][\w-]*):(?:[ \t]|$)", re.ASCII)
# Characters str.splitlines() breaks on besides "\n" (a lone "\r", form feed, U+2028 and
# so on): the two readers would split the block differently, so they're refused.
_ODD_BREAKS = frozenset("\r\x0b\x0c\x1c\x1d\x1e\x85  ")
NAME_KEY = "name"


def loose_name_reason(text: str) -> str | None:
    """Why the frontmatter's name can't be trusted, in words, or None when it's plain.

    Plain means: no frontmatter at all, or a block opened and closed by lines that are
    exactly `---`, with no `---` in between, holding only blank lines, `#` comments, plain
    `key: value` lines and,
    after a key, lines indented with spaces or `- ` list items; and at most one key
    spelled any way like `name`, written exactly `name:`.

    Args:
        text: The SKILL.md text.
    """
    lines = [line.removesuffix("\r") for line in text.lstrip("﻿").split("\n")]
    if not lines[0].startswith(_FENCE):
        return _leading_fence_reason(lines)
    if lines[0] != _FENCE:
        return "SKILL.md's first line must be exactly `---`."
    end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == _FENCE), None)
    if end is None or lines[end] != _FENCE:
        return "SKILL.md's frontmatter must end with a line that is exactly `---`."
    name_keys = 0
    has_key = False
    # Numbered as in the file: line 1 is the opening `---`.
    for number, line in enumerate(lines[1:end], 2):
        reason = _line_reason(number, line, has_key)
        if reason:
            return reason
        key = _KEY_LINE.match(line)
        has_key = has_key or key is not None
        if key and key.group(1).lower() == NAME_KEY:
            if key.group(1) != NAME_KEY:
                return f"SKILL.md's frontmatter key `{key.group(1)}` must be spelled `name`."
            name_keys += 1
    if name_keys > 1:
        return "SKILL.md's frontmatter has more than one `name:` key."
    return None


def _leading_fence_reason(lines: list[str]) -> str | None:
    """A refusal when a `---` hides after blank lines (a reader that trims would see a block)."""
    first = next((line for line in lines if line.strip()), "")
    return (
        "SKILL.md must start with `---` on its first line."
        if first.lstrip().startswith(_FENCE)
        else None
    )


def _line_reason(number: int, line: str, has_key: bool) -> str | None:
    """Why one frontmatter line isn't plain, or None.

    Args:
        number: The line's number in the file, named instead of quoting it.
        line: The line, without its line break.
        has_key: Whether a plain key line came before it (indented lines belong to one).
    """
    if _FENCE in line:
        return (
            "SKILL.md's frontmatter has a line with `---` inside it, where Claude Code "
            "would end the block. Take the `---` out."
        )
    if any(ch in _ODD_BREAKS for ch in line):
        return "SKILL.md's frontmatter has an unusual line break; use plain newlines."
    if not line.strip() or line.startswith("#") or _KEY_LINE.match(line):
        return None
    # Indented lines and column-0 list items only ever continue the key above them.
    if has_key and (line.startswith(" ") or line == "-" or line.startswith("- ")):
        return None
    return (
        f"Line {number} of SKILL.md isn't a plain `key: value` line, so the skill's name "
        "can't be checked. Use plain YAML keys at the start of the line."
    )

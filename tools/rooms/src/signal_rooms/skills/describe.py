"""A skill's `description:` as one safe line. Pure.

Part of skills/. The rules are a copy of the console's `skills/catalog/frontmatter.py` (tools stay
standalone). The text is hostile: any member can write it.
"""

import re
import unicodedata

MAX_DESCRIPTION = 200
# Only this much of SKILL.md is parsed: the file can be megabytes of hostile lines.
HEAD_CHARS = 16 * 1024
_TAG = re.compile(r"<[/!]?[A-Za-z][^<>]*>")
_MARKDOWN = re.compile(r"[`*_#>\[\]~|]")
_KEY = re.compile(r"^([A-Za-z][\w-]*):[ \t]*(.*)$")
_BLOCK_MARKS = (">", "|", ">-", "|-")


def _raw_description(text: str) -> str:
    """The `description` value of a leading `---` block, folded lines joined ("" if none)."""
    lines = text[:HEAD_CHARS].lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    parts: list[str] = []  # joined once: adding to a string per line is quadratic
    inside = False
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = _KEY.match(line)
        if match:
            inside = match.group(1).lower() == "description"
            if inside:
                found = match.group(2).strip()
                parts = [] if found in _BLOCK_MARKS else [found.strip("\"'")]
        elif inside:
            parts.append(line.strip())
    return " ".join(part for part in parts if part)


def description_of(text: str) -> str:
    """The description as one plain line: no tags, markdown marks, control or bidi characters."""
    plain = _MARKDOWN.sub("", _TAG.sub(" ", _raw_description(text)).replace("<", ""))
    kept = (ch for ch in plain if ch.isspace() or unicodedata.category(ch) not in ("Cc", "Cf"))
    line = " ".join("".join(kept).split())
    if len(line) <= MAX_DESCRIPTION:
        return line
    return line[: MAX_DESCRIPTION - 3].rstrip() + "..."

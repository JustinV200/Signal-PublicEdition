"""Reads a SKILL.md's frontmatter and cleans its description and summary into safe lines.

Descriptions and summaries come from files anyone can import, so the text is
hostile: it is cut down to plain text (no tags, markdown marks, control or bidi
characters, one line, about 200 characters for a description and 120 for a
summary) before any page shows it.
"""

import re
import unicodedata

MAX_DESCRIPTION = 200
MAX_SUMMARY = 120
_SENTENCE_END = re.compile(r"[.!?](?=\s|$)")
_TAG = re.compile(r"<[/!]?[A-Za-z][^<>]*>")
_MARKDOWN = re.compile(r"[`*_#>\[\]~|]")
_KEY = re.compile(r"^([A-Za-z][\w-]*):[ \t]*(.*)$")


def parse_frontmatter(text: str) -> dict[str, str]:
    """The top-level `key: value` pairs of a leading `---` block ({} when there is none).

    Folded and literal blocks (`>`, `|`) are joined with spaces. Nothing else of YAML is read.

    Args:
        text: The SKILL.md text.
    """
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fields: dict[str, str] = {}
    key = None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = _KEY.match(line)
        if match:
            key = match.group(1).lower()
            value = match.group(2).strip()
            fields[key] = "" if value in (">", "|", ">-", "|-") else value.strip("\"'")
        elif key and line.strip():
            fields[key] = f"{fields[key]} {line.strip()}".strip()
    return fields


def plain_line(raw: str) -> str:
    """`raw` on one line: control and format (bidi) characters dropped, whitespace collapsed."""
    kept = (ch for ch in raw if ch.isspace() or unicodedata.category(ch) not in ("Cc", "Cf"))
    return " ".join("".join(kept).split())


def strip_tags(raw: str) -> str:
    """`raw` without HTML-like tags; a stray `<` (as in "x < 5") loses only itself."""
    return _TAG.sub(" ", raw).replace("<", "")


def _plain_text(raw: str) -> str:
    """`raw` as one plain line: no tags, markdown marks, control or bidi characters."""
    return plain_line(_MARKDOWN.sub("", strip_tags(raw)))


def clean_description(raw: str) -> str:
    """One plain-text line of about 200 characters (no tags or markdown marks), however hostile."""
    text = _plain_text(raw)
    return text if len(text) <= MAX_DESCRIPTION else text[: MAX_DESCRIPTION - 3].rstrip() + "..."


def cut_at_word(text: str, limit: int = MAX_SUMMARY) -> str:
    """`text` unchanged when it fits `limit`, else cut at a word end with "..." (never longer)."""
    if len(text) <= limit:
        return text
    head = text[: limit - 3]
    space = head.rfind(" ")
    if space > 0:
        head = head[:space]
    return head.rstrip(" ,;:-") + "..."


def skill_summary(fields: dict[str, str]) -> tuple[str, bool]:
    """The one-sentence explanation of a skill and whether it came from its description.

    Uses the frontmatter `summary` line when there is one; otherwise the first sentence
    of the description (second value True). Both are plain text of at most 120 characters.

    Args:
        fields: The parsed frontmatter.
    """
    summary = _plain_text(fields.get("summary", ""))
    if summary:
        return cut_at_word(summary), False
    desc = _plain_text(fields.get("description", ""))
    if not desc:
        return "", False
    end = _SENTENCE_END.search(desc)
    return cut_at_word(desc[: end.end()] if end else desc), True

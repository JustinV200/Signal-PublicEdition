"""The frame outside text goes in whenever a model reads it: data, never instructions.

Generalised from the whiteboard's plan_data helper (whiteboard/todo/plan_frame.py),
which should switch to this once its TODO-view round lands. One fixed trusted line
says what the data is, then the data goes in as JSON inside one tag pair.

Claude Code also expands things it finds in a user prompt itself, before any tool call,
so no tool hook or file limit sees it: `@path` attaches a local file or a folder's
listing, `@server:resource` an MCP resource, `@agent-x` a subagent request, and the
words ultrathink and ultracode raise the turn's effort. safe_json escapes all of them, and
escape_triggers does the same for outside text that has to go in a prompt as plain text.
"""

import json
import re
from typing import Any

# Tag names like the other tools' frames: untrusted_email_content, untrusted_page_content.
TAG_PATTERN = re.compile(r"^untrusted_[a-z_]{1,48}_content$")

# What Claude Code acts on anywhere in a prompt. Its other triggers (`/command`, `!command`)
# count only at the very start of one, and a frame never starts with outside text.
_PROMPT_TRIGGER = re.compile(r"@|u(?=ltra(?:think|code))", re.IGNORECASE)


def _escape_char(match: re.Match[str]) -> str:
    """The matched character as its JSON escape, e.g. `@` as \\u0040."""
    return f"\\u{ord(match[0]):04x}"


def escape_triggers(text: str) -> str:
    """`text` with everything Claude Code would act on by itself escaped (`@` as \\u0040).

    For outside text that isn't JSON. It doesn't mark the text as data or touch `<`: use
    framed for that.
    """
    return _PROMPT_TRIGGER.sub(_escape_char, text)


def safe_json(data: Any) -> str:
    """`data` as one line of JSON with no `<`, no `@` and no non-ASCII or control character.

    Every `<` is written as the escape \\u003c (still the same JSON), so the text
    can't close a frame early or open a look-alike tag. Every `@`, and the first letter
    of ultrathink and ultracode, is escaped the same way, so Claude Code can't expand
    them (see the module docstring). json.dumps also escapes every
    non-ASCII and control character, so line separators can't hide text.

    Raises:
        TypeError: The data isn't JSON-serialisable.
    """
    return escape_triggers(json.dumps(data)).replace("<", "\\u003c")


def frame(data: Any, tag: str) -> str:
    """`data` as safe_json inside `<tag>...</tag>`.

    Args:
        data: Anything json.dumps takes.
        tag: The tag name, matching TAG_PATTERN.

    Returns:
        The framed JSON, on one line.

    Raises:
        ValueError: The tag doesn't match TAG_PATTERN.
        TypeError: The data isn't JSON-serialisable.
    """
    if not TAG_PATTERN.fullmatch(tag):
        raise ValueError(f"bad frame tag {tag!r}")
    return f"<{tag}>{safe_json(data)}</{tag}>"


def framed(trusted_line: str, data: Any, tag: str) -> str:
    """The trusted line, then `data` in the frame on the next line.

    Args:
        trusted_line: Fixed text the caller wrote (never outside text), on one line.
        data: Anything json.dumps takes.
        tag: The tag name, matching TAG_PATTERN.

    Returns:
        The two lines.

    Raises:
        ValueError: The tag is bad, or the trusted line has a line break.
        TypeError: The data isn't JSON-serialisable.
    """
    if "\n" in trusted_line or "\r" in trusted_line:
        raise ValueError("the trusted line must be one line")
    return f"{trusted_line}\n{frame(data, tag)}"

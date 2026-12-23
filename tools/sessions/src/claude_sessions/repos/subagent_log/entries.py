"""entries_of: one Claude Code log record as the plain-text entries the transcript view shows.

Every value is text; the web renders it as plain text, never HTML or markdown. Long text is
cut with its whitespace kept (`text.truncate` would collapse it).
"""

import json
from typing import Any

TEXT_MAX_CHARS = 8000
TOOL_INPUT_MAX_CHARS = 2000
IMAGE_MARK = "[image]"


def cut_text(text: str, max_chars: int) -> str:
    """Keep the first max_chars characters (whitespace intact) and say how many were dropped."""
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars]}\n… ({len(text) - max_chars} more characters not shown)"


def entries_of(record: dict[str, Any], offset: int) -> list[dict[str, Any]]:
    """The entries one log record holds.

    Args:
        record: One decoded log line.
        offset: Where its line starts in the file (stamped on every entry).

    Returns:
        prompt, text, tool_call and tool_result entries; other records give [].
    """
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    base = {"at": str(record.get("timestamp", "")), "offset": offset}
    kind = record.get("type")
    if kind == "user" and isinstance(content, str):
        return [{"kind": "prompt", "text": cut_text(content, TEXT_MAX_CHARS), **base}]
    if kind not in ("user", "assistant") or not isinstance(content, list):
        return []
    entries: list[dict[str, Any]] = []
    for block in content:
        entry = _entry_of(block, base) if isinstance(block, dict) else None
        if entry is not None:
            entries.append(entry)
    return entries


def _entry_of(block: dict[str, Any], base: dict[str, Any]) -> dict[str, Any] | None:
    """One content block as an entry; thinking and unknown blocks give None."""
    kind = block.get("type")
    if kind == "text":
        return {
            "kind": "text",
            "text": cut_text(str(block.get("text", "")), TEXT_MAX_CHARS),
            **base,
        }
    if kind == "tool_use":
        tool_input = json.dumps(block.get("input", {}), default=str)
        return {
            "kind": "tool_call",
            "name": str(block.get("name", "")),
            "tool_use_id": str(block.get("id", "")),
            "input": cut_text(tool_input, TOOL_INPUT_MAX_CHARS),
            **base,
        }
    if kind == "tool_result":
        return {
            "kind": "tool_result",
            "tool_use_id": str(block.get("tool_use_id", "")),
            "text": cut_text(_result_text(block.get("content")), TEXT_MAX_CHARS),
            "is_error": bool(block.get("is_error", False)),
            **base,
        }
    return None


def _result_text(content: Any) -> str:
    """A tool result's content as text: a string as is; a block list joined, images marked."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = []
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(str(block.get("text", "")))
        elif isinstance(block, dict) and block.get("type") == "image":
            parts.append(IMAGE_MARK)
    return "\n".join(parts)

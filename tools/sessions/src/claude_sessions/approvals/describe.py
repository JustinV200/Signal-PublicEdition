"""describe_tool_call: a short, readable description of a tool call for the approval dialog.

The CLI often supplies a full prompt sentence (ToolPermissionContext.title,
e.g. "Claude wants to read foo.txt"); when it does, that leads. The detail
line shows what will actually run or be touched (the command, file path or
URL), because the owner decides on that, not on the summary. Never raises,
whatever odd input Claude sends.
"""

import json
import unicodedata
from collections.abc import Mapping

from claude_sessions.text import truncate

# Enough to read a whole typical command; the dialog stays a sensible size.
MAX_DETAIL_CHARS = 300
MAX_TITLE_CHARS = 160

# The input field that best shows what each tool will do.
_DETAIL_FIELDS = {
    "Bash": "command",
    "PowerShell": "command",
    "Edit": "file_path",
    "MultiEdit": "file_path",
    "Write": "file_path",
    "Read": "file_path",
    "NotebookEdit": "notebook_path",
    "WebFetch": "url",
    "WebSearch": "query",
    "Glob": "pattern",
    "Grep": "pattern",
    "Agent": "description",
    "Task": "description",
}

# Tools whose input holds content (new text, a prompt) that the description never shows.
_NEVER_WHOLE = frozenset({"Edit", "MultiEdit", "Write", "NotebookEdit", "Agent", "Task"})

# Claude's tool names. OpenCode and Codex rename theirs to these; any other name, MCP tools
# aside, is one Signal can't vouch for. Those without a detail field show their whole input.
_KNOWN = frozenset(_DETAIL_FIELDS) | frozenset(
    [
        "Artifact",
        "AskUserQuestion",
        "BashOutput",
        "CronCreate",
        "CronDelete",
        "CronList",
        "EnterPlanMode",
        "EnterWorktree",
        "ExitPlanMode",
        "ExitWorktree",
        "KillShell",
        "LSP",
        "ListAgents",
        "ListMcpResourcesTool",
        "Monitor",
        "PushNotification",
        "ReadMcpResourceTool",
        "RemoteTrigger",
        "SandboxNetworkAccess",
        "ScheduleWakeup",
        "SendMessage",
        "SendUserFile",
        "Skill",
        "TaskCreate",
        "TaskGet",
        "TaskList",
        "TaskOutput",
        "TaskStop",
        "TaskUpdate",
        "TodoWrite",
        "ToolSearch",
        "Workflow",
    ]
)

# Input fields that can't change what a shell command does, so they may go unshown.
_HARMLESS_FIELDS = {
    "Bash": frozenset({"description", "timeout"}),
    "PowerShell": frozenset({"description", "timeout"}),
}


def describe_tool_call(
    tool_name: str,
    tool_input: Mapping[str, object],
    title: str | None = None,
    max_detail: int | None = None,
) -> str:
    """Describe a tool call in one or two short lines.

    Args:
        tool_name: The tool, e.g. "Bash" or "mcp__github__create_issue".
        tool_input: The tool's input as Claude sent it.
        title: The CLI's own prompt sentence, when it sent one.
        max_detail: Where the detail is cut instead of MAX_DETAIL_CHARS.

    Returns:
        A headline (the CLI's title, or "Use <tool>"), then the detail on a
        second line when there is one.
    """
    headline = truncate(title, MAX_TITLE_CHARS) if title and title.strip() else f"Use {tool_name}"
    given = tool_input if isinstance(tool_input, Mapping) else {}
    detail, _ = _detail(tool_name, given, max_detail or MAX_DETAIL_CHARS)
    return f"{headline}\n{detail}" if detail else headline


def is_shown_whole(
    tool_name: str,
    tool_input: Mapping[str, object],
    title: str | None = None,
    max_detail: int | None = None,
) -> bool:
    """Whether describe_tool_call shows the call whole: nothing cut, changed, hidden or left out.

    Shares its code with describe_tool_call, so the two can't disagree. A caller that offers
    Allow only for a call shown whole is the careful one.

    Args:
        tool_name: The tool.
        tool_input: The tool's input as Claude sent it.
        title: The CLI's own prompt sentence, when it sent one.
        max_detail: The limit describe_tool_call was given, when it was raised.

    Returns:
        False when the title or detail was shortened or had its whitespace changed, holds a
        character that hides or reorders text, or the input has a field the text doesn't show.
    """
    if not isinstance(tool_input, Mapping) or tool_name in _NEVER_WHOLE:
        return False
    if tool_name not in _KNOWN and not tool_name.startswith("mcp__"):
        return False
    if not _is_unchanged(tool_name, len(tool_name)):  # a hidden character in the name
        return False
    detail, is_whole = _detail(tool_name, tool_input, max_detail or MAX_DETAIL_CHARS)
    if not title or not title.strip():
        return is_whole
    # A title replaces "Use <tool>", so with no detail the tool's name must be in it.
    has_tool = bool(detail) or tool_name in title
    return is_whole and has_tool and _is_unchanged(title, MAX_TITLE_CHARS)


def _is_unchanged(text: str, max_chars: int) -> bool:
    """Whether truncate leaves the text as it is and it has no character that hides text."""
    if truncate(text, max_chars) != text:
        return False
    # Cf covers bidi marks and zero-width characters; Cc the rest of the control characters
    # (a newline or tab would already have been changed by truncate).
    return not any(unicodedata.category(char) in ("Cc", "Cf", "Zl", "Zp") for char in text)


def _is_empty(value: object) -> bool:
    # Only None and False are nothing: an empty string or list may still be what gets written.
    return value is None or value is False


def _detail(tool_name: str, tool_input: Mapping[str, object], max_chars: int) -> tuple[str, bool]:
    """The most telling input field (or the whole input as compact JSON), and whether it's whole."""
    field_name = _DETAIL_FIELDS.get(tool_name)
    value = tool_input.get(field_name) if field_name else None
    if field_name and isinstance(value, str) and value.strip():
        ignored = _HARMLESS_FIELDS.get(tool_name, frozenset()) | {field_name}
        has_rest = any(not _is_empty(v) for k, v in tool_input.items() if k not in ignored)
        # A raised limit is for a card that shows the command as it is, line breaks too.
        is_as_is = max_chars > MAX_DETAIL_CHARS and len(value) <= max_chars
        text = value if is_as_is else truncate(value, max_chars)
        return text, not has_rest and _is_unchanged(value, max_chars)
    if not tool_input:
        return "", True
    try:
        compact = json.dumps(dict(tool_input), ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        compact = repr(dict(tool_input))
    return truncate(compact, max_chars), _is_unchanged(compact, max_chars)

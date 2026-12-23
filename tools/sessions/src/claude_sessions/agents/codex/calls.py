"""A Codex request as a ToolCall in Claude's names, with the paths it names. None: decline."""

from collections.abc import Mapping
from pathlib import Path

from claude_sessions.agents.adapter import ToolCall
from claude_sessions.agents.codex.words import WRITES_OUTSIDE
from claude_sessions.approvals.describe import MAX_TITLE_CHARS

Found = tuple[ToolCall, tuple[Path, ...]] | None


def command_call(params: Mapping, cwd: Path) -> Found:
    """A shell command. Every card says it may write outside the folder: an escalated
    command asks in the same way as a sandboxed one.
    """
    command, run_in = params.get("command"), params.get("cwd")
    if params.get("kind") != "command" or params.get("approvalId") is not None:
        return None  # Input typed into a running shell, or a part of an approved command.
    if params.get("additionalPermissions") or params.get("networkApprovalContext"):
        return None
    if not isinstance(command, str) or not command.strip() or not isinstance(run_in, str):
        return None
    if not Path(run_in).resolve().is_relative_to(cwd.resolve()):
        return None
    words = _card_words(params.get("reason"))
    return ToolCall("Bash", {"command": command, "description": words}, words), ()


def _card_words(reason: object) -> str:
    """The model's reason on one line, cut so that the sentence after it is never lost."""
    said = " ".join(reason.split()) if isinstance(reason, str) else ""
    said = said[: MAX_TITLE_CHARS - len(WRITES_OUTSIDE) - 1].rstrip()
    return f"{said} {WRITES_OUTSIDE}" if said else WRITES_OUTSIDE


def file_call(params: Mapping, item: Mapping | None, cwd: Path) -> Found:
    """A patch: one Edit with every path it touches, move targets included."""
    changes = item.get("changes") if item is not None else None
    if params.get("grantRoot") is not None or not isinstance(changes, list) or not changes:
        return None
    named: list[str] = []
    for change in changes:
        kind = change.get("kind") if isinstance(change, Mapping) else None
        if not isinstance(kind, Mapping):
            return None
        moved = kind.get("move_path")
        for path in (change.get("path"), *(() if moved is None else (moved,))):
            if not isinstance(path, str) or not path:
                return None
            named.append(path)
    folder = cwd.resolve()
    # The card cuts a long list: what leaves the folder comes first.
    named.sort(key=lambda path: (folder / path).resolve().is_relative_to(folder))
    title = f"Change {len(named)} files" if len(named) > 1 else None
    call = ToolCall("Edit", {"file_path": ", ".join(named)}, title)
    return call, tuple(Path(path) for path in named)


def mcp_call(params: Mapping, servers: frozenset[str]) -> Found:
    """An MCP tool approval; any other elicitation, or a server Signal didn't pass, isn't one."""
    meta, server = params.get("_meta"), params.get("serverName")
    if not isinstance(meta, Mapping) or meta.get("codex_approval_kind") != "mcp_tool_call":
        return None
    tool, given = meta.get("tool_name"), meta.get("tool_params")
    if server not in servers or not isinstance(tool, str) or not tool or "__" in tool:
        return None
    if given is not None and not isinstance(given, Mapping):
        return None
    return ToolCall(f"mcp__{server}__{tool}", dict(given or {}), None), ()

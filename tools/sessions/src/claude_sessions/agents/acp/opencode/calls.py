"""calls: an OpenCode permission request -> the ToolCall the gate judges, and its paths.

Tools are known by their exact `name`, never by ACP `kind`. Anything else (also
opencode_worktree_remove, which stays in the model's list and asks like an edit) is None,
which refuses. So is a request without a name or input; an MCP tool may have no arguments.
"""

from collections.abc import Collection, Mapping
from pathlib import Path

from claude_sessions.agents.adapter import ToolCall

_PATH_KEYS = ("path", "filePath")
_FILE_TOOLS = {"read": "Read", "edit": "Edit", "write": "Write"}

Converted = tuple[ToolCall, tuple[Path, ...]]


def to_call(tool_call: Mapping, mcp_names: Collection[str], folder: Path) -> Converted | None:
    """Read one request's toolCall.

    Args:
        tool_call: ACP's toolCall, with OpenCode's `name` and `rawInput`.
        mcp_names: The MCP servers Signal passed.
        folder: The agent's folder; a shell command must run in it.

    Returns:
        The call in Claude's names with every path it names, or None to refuse it.
    """
    name, given = tool_call.get("name"), tool_call.get("rawInput")
    if not isinstance(name, str) or not isinstance(given, Mapping):
        return None
    if name == "shell":
        return _shell(given, folder)
    if name in _FILE_TOOLS:
        return _file(_FILE_TOOLS[name], given)
    if name == "glob":
        return _glob(given)
    return _mcp(name, given, mcp_names)


def _shell(given: Mapping, folder: Path) -> Converted | None:
    command = given.get("command")
    if not isinstance(command, str) or not command.strip() or given.get("background"):
        return None
    tool_input = {key: given[key] for key in ("command", "description", "timeout") if key in given}
    elsewhere = []  # Folders the card has to name: left unshown, "ls" would look like here.
    root = folder.resolve()
    for key in ("workdir", "cwd"):
        if key not in given:
            continue
        where = given[key]
        if not isinstance(where, str) or not (root / where).resolve().is_relative_to(root):
            return None
        if key == "workdir" or (root / where).resolve() != root:
            elsewhere.append(where)
    if not elsewhere:
        return ToolCall("Bash", tool_input, None), ()
    where = ", ".join(dict.fromkeys(elsewhere))
    tool_input["description"] = f"{tool_input.get('description', '')} (in {where})".strip()
    return ToolCall("Bash", tool_input, f"Run a command in {where}"), ()


def _file(tool_name: str, given: Mapping) -> Converted | None:
    named = [given[key] for key in _PATH_KEYS if key in given]
    # Two spellings that differ: which one the CLI would use isn't ours to guess.
    if not named or any(not isinstance(p, str) or not p for p in named) or len(set(named)) > 1:
        return None
    rest = {key: value for key, value in given.items() if key not in _PATH_KEYS}
    return ToolCall(tool_name, {**rest, "file_path": named[0]}, None), _spellings(named[0])


def _glob(given: Mapping) -> Converted | None:
    pattern, root = given.get("pattern"), given.get("path", ".")
    if not isinstance(pattern, str) or not pattern or not isinstance(root, str):
        return None
    paths = _spellings(root or ".")
    # A pattern can leave the folder by itself.
    if pattern.startswith(("/", "~")) or ".." in Path(pattern).parts:
        paths += _spellings(str(Path(root or ".") / pattern))
    tool_input = {"pattern": pattern} | ({"path": root} if "path" in given else {})
    return ToolCall("Glob", tool_input, None), paths


def _spellings(path: str) -> tuple[Path, ...]:
    """The path as written, and with "~" as the home folder: all of them must pass."""
    written = Path(path)
    return (written, written.expanduser()) if path.startswith("~") else (written,)


def _mcp(name: str, given: Mapping, mcp_names: Collection[str]) -> Converted | None:
    """`<server>_<tool>` of a server Signal passed, longest server name first."""
    for server in sorted(mcp_names, key=len, reverse=True):
        tool = name.removeprefix(f"{server}_")
        if tool != name and tool and server != "opencode":
            return ToolCall(f"mcp__{server}__{tool}", dict(given), None), ()
    return None

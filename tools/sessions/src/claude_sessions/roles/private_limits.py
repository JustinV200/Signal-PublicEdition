"""private_limits: a private agent's tools, for the adapter that runs it (daemon.private).

It is one agent: no helpers and no Signal MCP servers, so nothing it reads can travel to
another agent. It reads and edits its own worktree and may ask questions. Shell, web and
mail are there only when the owner ticked them, and each such call is asked: web and mail
send text off this PC, and so can the shell. A command that only reads needs neither tick
nor asking (agents/tool_gate.py lets it through).
"""

from claude_sessions.roles.limits import ASK_TOOL, RoleLimits

_FILE_TOOLS = ("Read", "Glob", "Edit")
# Ticked name -> the tools it adds.
_TICKED_TOOLS = {
    "shell": ("Bash",),
    "web": ("WebFetch", "WebSearch"),
    "mail": ("mcp__mail__*",),
}


def private_limits(allow: tuple[str, ...]) -> RoleLimits:
    """The limits for a private agent allowed these outside tools ("shell", "web", "mail")."""
    ticked = tuple(tool for name, tools in _TICKED_TOOLS.items() if name in allow for tool in tools)
    builtin = (*_FILE_TOOLS, ASK_TOOL)
    return RoleLimits(
        allowed=(*builtin, *ticked),
        auto_approved=_FILE_TOOLS,
        owner_asked=ticked,
        builtin_tools=(*builtin, *(tool for tool in ticked if not tool.startswith("mcp__"))),
    )

"""Role environment: tells a session's CLI, and the MCP servers it starts, which agent it is.

agents/claude/options.py puts these in every managed session's CLI environment;
the CLI passes its environment on to the MCP servers it starts. The sessions MCP
server reads it to keep answer_approval to main (mcp/tools/approval_tools.py).
"""

from collections.abc import Mapping

from claude_sessions.roles.limits import MAIN_ROLE

ROLE_ENV = "SIGNAL_AGENT_ROLE"
AGENT_ID_ENV = "SIGNAL_AGENT_ID"
# The role value for a session with no role (a plain managed session).
NO_ROLE = "none"


def role_env(role: str | None, agent_id: str | None) -> dict[str, str]:
    """The environment variables naming an agent's role and id.

    Both are always set, also for no role: the SDK starts the CLI with the
    daemon's own environment plus these, and a daemon that main's MCP server
    started inherits main's values, which must not reach other sessions.

    Args:
        role: "main", "manager", "adopted", or None.
        agent_id: The agent's managed id, or None.

    Returns:
        {ROLE_ENV: ..., AGENT_ID_ENV: ...}.
    """
    return {ROLE_ENV: role or NO_ROLE, AGENT_ID_ENV: agent_id or ""}


def is_main_env(environ: Mapping[str, str]) -> bool:
    """Whether environ is main's (the daemon launched this process tree as main)."""
    return environ.get(ROLE_ENV) == MAIN_ROLE

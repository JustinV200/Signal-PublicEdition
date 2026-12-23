"""Which surface this process serves, from SIGNAL_BRIEF_SURFACE.

The sessions daemon sets it to "managed" for the headless sessions it runs, so
their brief tools and prompt hook never ack anything: the owner isn't watching them.
Unset (a normal Claude Code session) is "session". .mcp.json never sets it.

The daemon also sets SIGNAL_AGENT_ID, the managed agent's id; that's who an ask's answer
goes back to (the "logger"). The model never supplies it.
"""

from collections.abc import Mapping

from signal_brief import LOGGER_PATTERN

SURFACE_ENV = "SIGNAL_BRIEF_SURFACE"
LOGGER_ENV = "SIGNAL_AGENT_ID"
MANAGED = "managed"
SESSION = "session"


def brief_surface(environ: Mapping[str, str]) -> str:
    """The surface: MANAGED when the sessions daemon started this session, else SESSION."""
    return MANAGED if environ.get(SURFACE_ENV, "").strip() == MANAGED else SESSION


def brief_logger(environ: Mapping[str, str]) -> str:
    """The managed agent id this process runs under, or "" when it isn't a valid one."""
    agent_id = environ.get(LOGGER_ENV, "").strip()
    return agent_id if LOGGER_PATTERN.fullmatch(agent_id) else ""

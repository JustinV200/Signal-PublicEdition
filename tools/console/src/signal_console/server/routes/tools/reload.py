"""Asking the daemon to reload agents after an Active switch (a helper; no routes).

Scoped to this repo, since agents elsewhere never load its `.mcp.json`, and skipped when
none of the switched tools adds an MCP server or a hook.
"""

from typing import Any

from signal_console.agents import DaemonError
from signal_console.paths import REPO_ROOT
from signal_console.server.services import Services
from signal_console.server.tool_pages.frame.registry import load_registry

ROUTES = ()

RELOAD_OP = "reload_tools"
# What a daemon from before the `repo` argument answers with.
OLD_DAEMON_WORDS = "doesn't take"


async def reload_agents(services: Services, switched: list[str]) -> dict[str, Any] | None:
    """Reload live agents for `switched` tools; None when none has servers or hooks.

    A failure is reported, not raised: the switch already happened, so a daemon that is
    down only means live agents keep their old tools until they restart.
    """
    registry = load_registry()
    facts = (registry.get(tool) for tool in switched)
    if not any(f.mcp or f.hooks for f in facts if f):
        return None
    try:
        try:
            result = await services.daemon.call(RELOAD_OP, {"repo": str(REPO_ROOT)})
        except DaemonError as error:
            if OLD_DAEMON_WORDS not in str(error):
                raise
            # A daemon from before the scoped reload: it reloads every agent, as it used to.
            result = await services.daemon.call(RELOAD_OP, {})
    except DaemonError as error:
        return {"ok": False, "error": error.public_text()}
    return {"ok": True, "result": result}

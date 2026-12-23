"""run_stdio_server: serves the sessions MCP tools on stdin/stdout, wired to the real daemon.

This is what `sessions mcp` runs. stdout is the MCP protocol channel, so
nothing here prints; logging goes to stderr.
"""

import logging
import os
from functools import partial
from typing import Any

from claude_sessions.config import Settings
from claude_sessions.ipc import call_running_daemon
from claude_sessions.ipc.sender import OUTSIDE_SENDER, add_sender
from claude_sessions.mcp.app import build_server
from claude_sessions.mcp.tools.common import DaemonCall
from claude_sessions.roles import AGENT_ID_ENV

logger = logging.getLogger(__name__)


def name_sender(daemon: DaemonCall) -> DaemonCall:
    """A daemon call that names this server's agent on every op that asks.

    The id comes from the environment the daemon gave the CLI, never from the model.
    """
    sender = os.environ.get(AGENT_ID_ENV, "").strip() or OUTSIDE_SENDER

    async def call(op: str, args: dict[str, Any]) -> Any:
        return await daemon(op, add_sender(op, args, sender))

    return call


def run_stdio_server(settings: Settings) -> None:
    """Serve until the MCP client closes stdin.

    Args:
        settings: Repo roots for listings, and the daemon's address (started on first use).
    """
    server = build_server(settings, name_sender(partial(call_running_daemon, settings)))
    logger.info("sessions MCP server ready on stdio (daemon port %d)", settings.daemon_port)
    server.run("stdio")

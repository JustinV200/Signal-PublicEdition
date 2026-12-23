"""build_server: the rooms MCPServer with its seven tools, and run_stdio_server.

Behaviour is in tools.py and model-facing text in descriptions.py. stdout is the protocol
channel, so nothing here prints.
"""

import logging
import os
from collections.abc import Mapping
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from signal_rooms.daemon import DaemonClient
from signal_rooms.mcp import descriptions
from signal_rooms.mcp.tools import RoomTools
from signal_rooms.paths import state_dir

logger = logging.getLogger(__name__)

# Claude Code names the tools mcp__rooms__<tool>; the .mcp.json key must match.
SERVER_NAME = "rooms"
SERVER_VERSION = "0.1.0"

_READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=True)
_CHANGES = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True)


def build_server(
    client: DaemonClient | None = None,
    folder: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> MCPServer:
    """Create the rooms MCP server.

    Args:
        client: Reaches the daemon with the CLI token; tests pass a fake.
        folder: The rooms state folder (tests pass another).
        environ: The session's environment, for the share label.

    Returns:
        The server, ready for run("stdio") or an in-process mcp.Client.
    """
    folder = folder or state_dir()
    # Never console=True: a console-only route then answers 403 whatever a tool sends.
    tools = RoomTools(client or DaemonClient(folder), folder, environ or os.environ)
    server = MCPServer(
        SERVER_NAME, instructions=descriptions.SERVER_INSTRUCTIONS, version=SERVER_VERSION
    )
    for name, handler, description, annotations in (
        ("room_list", tools.room_list, descriptions.ROOM_LIST, _READ_ONLY),
        ("room_read", tools.room_read, descriptions.ROOM_READ, _READ_ONLY),
        ("intent_start", tools.intent_start, descriptions.INTENT_START, _CHANGES),
        ("intent_end", tools.intent_end, descriptions.INTENT_END, _CHANGES),
        ("share_file", tools.share_file, descriptions.SHARE_FILE, _CHANGES),
        ("ask_member_agent", tools.ask_member_agent, descriptions.ASK_MEMBER_AGENT, _CHANGES),
        ("wip_peers", tools.wip_peers, descriptions.WIP_PEERS, _READ_ONLY),
    ):
        # Results are text (words plus a frame), so no structured output schema.
        server.add_tool(
            handler,
            name=name,
            description=description,
            annotations=annotations,
            structured_output=False,
        )
    return server


def run_stdio_server() -> None:
    """Serve until the MCP client closes stdin (`rooms mcp`)."""
    logger.info("rooms MCP server ready on stdio")
    build_server().run("stdio")

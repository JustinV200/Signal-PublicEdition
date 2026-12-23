"""build_server: the rcs MCPServer with every tool registered, and run_stdio_server for `rcs mcp`.

Tool behaviour lives in tools.py and model-facing text in descriptions.py;
this file only names the tools and wires them up, so tests can build the same
server around a fake gmcli. stdout is the protocol channel, so nothing here prints.
"""

import logging
from collections.abc import Awaitable, Callable

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from signal_brief import BriefPaths

from rcs_tool import __version__
from rcs_tool.config import RcsConfig, StatePaths, load_config
from rcs_tool.mcp_server import descriptions
from rcs_tool.mcp_server.tools import RcsTools

logger = logging.getLogger(__name__)

# Claude Code names the tools mcp__rcs__<tool>; the .mcp.json key must match.
SERVER_NAME = "rcs"

# Reads a local archive only; nothing reaches the network or the phone.
_READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
# rcs_notify texts the owner's own self-chat (or holds the text in their brief); rcs_send and
# rcs_send_new text other people (off unless rcs.toml send.enabled).
_SENDS = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True)


def build_server(
    config: RcsConfig, paths: StatePaths, brief_paths: BriefPaths | None = None
) -> MCPServer:
    """Create the rcs MCP server.

    Args:
        config: rcs.toml (engine command and hash, poll interval, notify and send limits).
        paths: The state folder.
        brief_paths: Where held notify texts go (default: the real brief).

    Returns:
        The server, ready for run("stdio") or an in-process mcp.Client.
    """
    tools = RcsTools(config, paths, brief_paths or BriefPaths())
    server = MCPServer(
        SERVER_NAME, instructions=descriptions.SERVER_INSTRUCTIONS, version=__version__
    )
    specs: tuple[tuple[str, Callable[..., Awaitable[str]], str, ToolAnnotations], ...] = (
        ("rcs_status", tools.rcs_status, descriptions.RCS_STATUS, _READ_ONLY),
        ("rcs_conversations", tools.rcs_conversations, descriptions.RCS_CONVERSATIONS, _READ_ONLY),
        ("rcs_read", tools.rcs_read, descriptions.RCS_READ, _READ_ONLY),
        ("rcs_search", tools.rcs_search, descriptions.RCS_SEARCH, _READ_ONLY),
        ("rcs_notify", tools.rcs_notify, descriptions.RCS_NOTIFY, _SENDS),
        ("rcs_send", tools.rcs_send, descriptions.RCS_SEND, _SENDS),
        ("rcs_send_new", tools.rcs_send_new, descriptions.RCS_SEND_NEW, _SENDS),
    )
    for name, handler, description, annotations in specs:
        # Results are text (a frame, JSON or a sentence), so no structured output schema.
        server.add_tool(
            handler,
            name=name,
            description=description,
            annotations=annotations,
            structured_output=False,
        )
    return server


def run_stdio_server(paths: StatePaths) -> None:
    """Serve until the MCP client closes stdin.

    Raises:
        ConfigError: rcs.toml is invalid.
    """
    server = build_server(load_config(paths.config), paths)
    logger.info("rcs MCP server ready on stdio")
    server.run("stdio")

"""build_server: the scheduler MCPServer with every tool registered, and run_stdio_server.

Behaviour lives in tools.py and model-facing text in descriptions.py; this file only names
the tools and wires them up, so tests build the same server around a temp state folder and
a fake brief CLI. stdout is the protocol channel, so nothing here prints.
"""

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from signal_scheduler.client import ToolRunner, run_tool
from signal_scheduler.mcp import descriptions
from signal_scheduler.mcp.tools import ScheduleTools
from signal_scheduler.paths import STATE_DIR

logger = logging.getLogger(__name__)

# Claude Code names the tools mcp__scheduler__<tool>; the .mcp.json key must match.
SERVER_NAME = "scheduler"
SERVER_VERSION = "0.1.0"

_READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
_CHANGES = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
_DELETES = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)


def build_server(
    state_dir: Path = STATE_DIR, runner: ToolRunner = run_tool, **env_overrides: Any
) -> MCPServer:
    """Create the scheduler MCP server.

    Args:
        state_dir: The scheduler's .state folder.
        runner: Runs the brief's CLI (tests pass a fake).
        env_overrides: Extra CliEnv fields (tests set the clock, zone and settings).

    Returns:
        The server, ready for run("stdio") or an in-process mcp.Client.
    """
    tools = ScheduleTools(state_dir, runner, **env_overrides)
    server = MCPServer(
        SERVER_NAME, instructions=descriptions.SERVER_INSTRUCTIONS, version=SERVER_VERSION
    )
    specs: tuple[tuple[str, Callable[..., Awaitable[str]], str, ToolAnnotations], ...] = (
        ("schedule_list", tools.schedule_list, descriptions.SCHEDULE_LIST, _READ_ONLY),
        ("schedule_add", tools.schedule_add, descriptions.SCHEDULE_ADD, _CHANGES),
        ("schedule_edit", tools.schedule_edit, descriptions.SCHEDULE_EDIT, _CHANGES),
        ("schedule_pause", tools.schedule_pause, descriptions.SCHEDULE_PAUSE, _CHANGES),
        ("schedule_resume", tools.schedule_resume, descriptions.SCHEDULE_RESUME, _CHANGES),
        ("schedule_delete", tools.schedule_delete, descriptions.SCHEDULE_DELETE, _DELETES),
        ("schedule_run", tools.schedule_run, descriptions.SCHEDULE_RUN, _CHANGES),
        ("schedule_preview", tools.schedule_preview, descriptions.SCHEDULE_PREVIEW, _READ_ONLY),
    )
    for name, handler, description, annotations in specs:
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
    """Serve until the MCP client closes stdin (`scheduler mcp`)."""
    logger.info("scheduler MCP server ready on stdio")
    build_server().run("stdio")

"""The scheduler's MCP server (`scheduler mcp`): the schedule_* tools for main.

Public API: SERVER_NAME, build_server(state_dir, runner), run_stdio_server().
Depends on: cli (in-process), store (the token), notify (the brief), client, mcp (the SDK).
"""

from signal_scheduler.mcp.app import SERVER_NAME, build_server, run_stdio_server

__all__ = ["SERVER_NAME", "build_server", "run_stdio_server"]

"""signal_rooms.mcp: the `rooms` MCP server for the user's own agents (`rooms mcp`)."""

from signal_rooms.mcp.app import SERVER_NAME, build_server, run_stdio_server

__all__ = ["SERVER_NAME", "build_server", "run_stdio_server"]

"""Public API of rcs_tool.mcp_server: the stdio MCP server named "rcs"."""

from rcs_tool.mcp_server.app import SERVER_NAME, build_server, run_stdio_server

__all__ = ["SERVER_NAME", "build_server", "run_stdio_server"]

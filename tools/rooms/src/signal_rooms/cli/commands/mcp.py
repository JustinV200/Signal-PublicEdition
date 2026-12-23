"""`rooms mcp`: serve the rooms tools to the user's own agents over stdio."""

import argparse


def register(commands: argparse._SubParsersAction) -> None:
    """Add `rooms mcp` to the CLI."""
    mcp = commands.add_parser("mcp", help="serve the rooms MCP tools on stdio")
    mcp.set_defaults(handler=_mcp)


def _mcp(args: argparse.Namespace) -> int:
    # Imported here: every command module is imported for every command, and the SDK is slow.
    from signal_rooms.mcp import run_stdio_server

    run_stdio_server()
    return 0

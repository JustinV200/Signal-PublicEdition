"""How the scheduler reaches the rest of Signal: the sessions daemon and other tools' CLIs.

Public API: DaemonClient, DaemonError (the sessions daemon), run_tool, tool_argv,
uv_run_argv, ToolResult, ToolRunner, ToolCliError (another tool's CLI), NO_WINDOW (the
creation flag that keeps a child's console window from flashing on Windows).
Depends on: paths.
"""

from signal_scheduler.client.daemon_client import DaemonClient, DaemonError
from signal_scheduler.client.tool_cli import (
    NO_WINDOW,
    ToolCliError,
    ToolResult,
    ToolRunner,
    run_tool,
    tool_argv,
    uv_run_argv,
)

__all__ = [
    "NO_WINDOW",
    "DaemonClient",
    "DaemonError",
    "ToolCliError",
    "ToolResult",
    "ToolRunner",
    "run_tool",
    "tool_argv",
    "uv_run_argv",
]

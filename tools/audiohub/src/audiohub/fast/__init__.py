"""Public API of audiohub.fast: the voice fast path (fixed commands that skip main)."""

from audiohub.fast.actions import MUSIC_TOOLS, FastPath
from audiohub.fast.cli_runner import CliRunner, FastCommandError, run_tool_cli, tool_argv
from audiohub.fast.commands import NEW, FastCommand

__all__ = [
    "MUSIC_TOOLS",
    "NEW",
    "CliRunner",
    "FastCommand",
    "FastCommandError",
    "FastPath",
    "run_tool_cli",
    "tool_argv",
]

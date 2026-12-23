"""Sync: bring a venv up to date with its uv.lock, safely, and say when one is behind.

`setup sync <name>|--all` (command.py) runs `uv sync` and never stops or starts anything;
when files are held it lists the holders (holders.py) and the steps to free them (plan.py).
marker.py keeps the `signal-synced` marker that `setup status` compares with uv.lock.
shim.py says whether the MCP shim's venv is ready, and syncs it.

Public API: behind_hint, write_marker, uses_shim, has_program, is_ready, sync_shim,
MCP_FILE, SYNC_COMMAND. The command is imported from `sync.command`: it
needs `autostart`, which needs `steps`, which needs this package's marker, so exporting it
here would be a cycle.
"""

from signal_setup.sync.marker import behind_hint, write_marker
from signal_setup.sync.shim import (
    MCP_FILE,
    SYNC_COMMAND,
    has_program,
    is_ready,
    sync_shim,
    uses_shim,
)

__all__ = [
    "MCP_FILE",
    "SYNC_COMMAND",
    "behind_hint",
    "has_program",
    "is_ready",
    "sync_shim",
    "uses_shim",
    "write_marker",
]

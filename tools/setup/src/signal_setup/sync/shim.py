"""The MCP shim's venv (packages/mcpshim): whether it's ready, and syncing it.

The servers in .mcp.example.json start with `uv run --project packages/mcpshim --no-sync`,
so nothing builds that venv on its own: wiring syncs it (wiring.apply_plan) and a tool's
health check fails without it (verify.py).
"""

import json
from collections.abc import Callable, Iterable
from pathlib import Path

from signal_setup import platforms
from signal_setup.sync import marker

SHIM_NAME = "mcpshim"
PACKAGE_NAME = "signal-mcpshim"
SHIM_PROJECT = Path("packages") / SHIM_NAME
SYNC_COMMAND = f"uv run --project tools/setup --frozen setup sync {SHIM_NAME}"
MCP_EXAMPLE = ".mcp.example.json"
MCP_FILE = ".mcp.json"


def uses_shim(root: Path, servers: Iterable[str], file: str = MCP_EXAMPLE) -> bool:
    """True when `file` starts any of `servers` through the shim.

    The example is what setup would write; MCP_FILE is what Claude Code starts now.
    False when the file can't be read or has none of them.
    """
    try:
        entries = json.loads((root / file).read_text("utf-8"))["mcpServers"]
        args = [entries[name].get("args", []) for name in servers if name in entries]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    return any(SHIM_PROJECT.as_posix() in each for each in args if isinstance(each, list))


def has_program(root: Path) -> bool:
    """True when the shim's venv holds the `mcpshim` program."""
    windows = platforms.current() == platforms.WINDOWS
    program = f"Scripts/{SHIM_NAME}.exe" if windows else f"bin/{SHIM_NAME}"
    return (root / SHIM_PROJECT / ".venv" / program).is_file()


def is_ready(root: Path) -> bool:
    """True when the program is there and the venv isn't behind uv.lock."""
    return has_program(root) and not marker.is_behind(root / SHIM_PROJECT)


def sync_shim(root: Path, say: Callable[[str], None]) -> bool:
    """What `setup sync mcpshim` does, reporting through `say`. True when the program is
    there afterwards; False when files were held or it failed (nothing is stopped)."""
    # Imported here: command needs autostart -> steps -> wiring, which imports this module.
    from signal_setup.sync import command

    deps = command.default_deps()
    deps.say = say
    try:
        return command.sync_one(root, SHIM_NAME, root / SHIM_PROJECT, deps) and has_program(root)
    except OSError as error:
        say(f"{SHIM_NAME}: couldn't sync ({error}).")
        return False
